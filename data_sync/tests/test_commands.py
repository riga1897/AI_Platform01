"""
Тесты management-команд import_data и export_data.

Команды теперь работают асинхронно: создают Job со статусом PENDING
и ставят Celery-задачу в очередь. Celery-вызов мокается через monkeypatch,
чтобы не требовать реального брокера.
"""

from __future__ import annotations

import textwrap
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from data_sync.models import ExportJob, ImportJob
from network.models import Category, NetworkNode

# ---------------------------------------------------------------------------
# Фикстуры
# ---------------------------------------------------------------------------


@pytest.fixture()
def node(db) -> NetworkNode:
    return NetworkNode.objects.create(
        name="КомандЗавод",
        node_type=NetworkNode.NodeType.FACTORY,
        email="cmd@factory.ru",
        country="Россия",
        city="Омск",
        street="ул. Тест",
        house_number="1",
    )


@pytest.fixture()
def category(db) -> Category:
    return Category.objects.create(name="Гаджеты", slug="gadgets")


@pytest.fixture()
def nodes_csv(tmp_path: Path) -> Path:
    p = tmp_path / "nodes.csv"
    p.write_text(
        textwrap.dedent("""\
            name,node_type,email,country,city,street,house_number,debt,supplier_name
            ИмпортЗавод,FACTORY,import@f.ru,Россия,Казань,ул. Импорта,1,0,
        """),
        encoding="utf-8",
    )
    return p


@pytest.fixture()
def products_csv(tmp_path: Path, node, category) -> Path:
    p = tmp_path / "products.csv"
    p.write_text(
        textwrap.dedent(f"""\
            name,model,release_date,network_node_name,category_name,description,brand,sku,price,currency,stock
            Гаджет Pro,GP-1,2024-01-01,{node.name},{category.name},Описание,TestBrand,SKU-GP-1,5990.00,RUB,10
        """),
        encoding="utf-8",
    )
    return p


# ---------------------------------------------------------------------------
# import_data — async mode (commands enqueue, not execute)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestImportDataCommand:
    def test_creates_pending_job(self, nodes_csv):
        """Команда создаёт ImportJob со статусом PENDING."""
        with patch("data_sync.tasks.run_import_job.delay") as mock_delay:
            mock_delay.return_value = MagicMock()
            out = StringIO()
            call_command(
                "import_data",
                "--model=nodes",
                f"--file={nodes_csv}",
                "--format=csv",
                "--mode=upsert",
                stdout=out,
            )

        job = ImportJob.objects.latest("id")
        assert job.status == ImportJob.Status.PENDING
        assert job.model_name == "nodes"
        assert job.file_format == "csv"
        assert job.import_mode == "upsert"

    def test_enqueues_task_with_correct_args(self, nodes_csv):
        """Команда вызывает run_import_job.delay с job_id и путём к файлу."""
        with patch("data_sync.tasks.run_import_job.delay") as mock_delay:
            mock_delay.return_value = MagicMock()
            out = StringIO()
            call_command(
                "import_data",
                "--model=nodes",
                f"--file={nodes_csv}",
                "--format=csv",
                "--mode=upsert",
                stdout=out,
            )

        job = ImportJob.objects.latest("id")
        mock_delay.assert_called_once_with(job.pk, str(nodes_csv.resolve()))

    def test_stdout_queued_message(self, nodes_csv):
        """Команда выводит сообщение о постановке в очередь."""
        with patch("data_sync.tasks.run_import_job.delay"):
            out = StringIO()
            call_command(
                "import_data",
                "--model=nodes",
                f"--file={nodes_csv}",
                "--format=csv",
                stdout=out,
            )
        assert "очередь" in out.getvalue()

    def test_products_creates_pending_job(self, products_csv):
        """Команда создаёт ImportJob для products со статусом PENDING."""
        with patch("data_sync.tasks.run_import_job.delay"):
            out = StringIO()
            call_command(
                "import_data",
                "--model=products",
                f"--file={products_csv}",
                "--format=csv",
                "--mode=upsert",
                stdout=out,
            )

        job = ImportJob.objects.latest("id")
        assert job.status == ImportJob.Status.PENDING
        assert job.model_name == "products"

    def test_file_not_found_raises_command_error(self, db):
        """Если файл не существует, команда бросает CommandError без создания Job."""
        with pytest.raises(CommandError, match="Файл не найден"):
            call_command(
                "import_data",
                "--model=nodes",
                "--file=/nonexistent/path/file.csv",
                "--format=csv",
            )
        assert ImportJob.objects.count() == 0

    def test_file_name_stored_in_job(self, nodes_csv):
        """file_name в Job равен basename файла."""
        with patch("data_sync.tasks.run_import_job.delay"):
            call_command(
                "import_data",
                "--model=nodes",
                f"--file={nodes_csv}",
                "--format=csv",
            )

        job = ImportJob.objects.latest("id")
        assert job.file_name == nodes_csv.name


# ---------------------------------------------------------------------------
# export_data — async mode (commands enqueue, not execute)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestExportDataCommand:
    def test_creates_pending_job(self, node, tmp_path):
        """Команда создаёт ExportJob со статусом PENDING."""
        out_path = tmp_path / "out_nodes.csv"
        with patch("data_sync.tasks.run_export_job.delay"):
            out = StringIO()
            call_command(
                "export_data",
                "--model=nodes",
                "--format=csv",
                f"--output={out_path}",
                stdout=out,
            )

        job = ExportJob.objects.latest("id")
        assert job.status == ExportJob.Status.PENDING
        assert job.model_name == "nodes"
        assert job.file_format == "csv"

    def test_enqueues_task_with_job_id(self, node, tmp_path):
        """Команда вызывает run_export_job.delay с job_id."""
        out_path = tmp_path / "out_nodes.csv"
        with patch("data_sync.tasks.run_export_job.delay") as mock_delay:
            out = StringIO()
            call_command(
                "export_data",
                "--model=nodes",
                "--format=csv",
                f"--output={out_path}",
                stdout=out,
            )

        job = ExportJob.objects.latest("id")
        mock_delay.assert_called_once_with(job.pk)

    def test_stdout_queued_message(self, node, tmp_path):
        """Команда выводит сообщение о постановке в очередь."""
        out_path = tmp_path / "nodes_msg.csv"
        with patch("data_sync.tasks.run_export_job.delay"):
            out = StringIO()
            call_command(
                "export_data",
                "--model=nodes",
                "--format=csv",
                f"--output={out_path}",
                stdout=out,
            )
        assert "очередь" in out.getvalue()

    def test_output_path_stored_in_job(self, node, tmp_path):
        """output_path в Job соответствует переданному пути."""
        out_path = tmp_path / "nodes_path_test.csv"
        with patch("data_sync.tasks.run_export_job.delay"):
            call_command(
                "export_data",
                "--model=nodes",
                "--format=csv",
                f"--output={out_path}",
            )

        job = ExportJob.objects.latest("id")
        assert str(out_path) in job.output_path

    def test_default_output_path_in_job(self, node):
        """Без --output путь по умолчанию содержит media/exports/<model>.<format>."""
        with patch("data_sync.tasks.run_export_job.delay"):
            call_command(
                "export_data",
                "--model=nodes",
                "--format=csv",
            )

        job = ExportJob.objects.latest("id")
        assert "nodes.csv" in job.output_path

    def test_node_id_filter_stored_in_job(self, node, tmp_path):
        """--node-id сохраняется в ExportJob.node_id_filter."""
        out_path = tmp_path / "filtered.csv"
        with patch("data_sync.tasks.run_export_job.delay"):
            call_command(
                "export_data",
                "--model=products",
                "--format=csv",
                f"--output={out_path}",
                f"--node-id={node.pk}",
            )

        job = ExportJob.objects.latest("id")
        assert job.node_id_filter == node.pk

    def test_xlsx_job_created_with_correct_format(self, node, tmp_path):
        """Команда создаёт ExportJob с file_format='xlsx'."""
        out_path = tmp_path / "nodes.xlsx"
        with patch("data_sync.tasks.run_export_job.delay"):
            call_command(
                "export_data",
                "--model=nodes",
                "--format=xlsx",
                f"--output={out_path}",
            )

        job = ExportJob.objects.latest("id")
        assert job.file_format == "xlsx"
        assert job.model_name == "nodes"
        assert job.status == ExportJob.Status.PENDING


# ---------------------------------------------------------------------------
# export_data --format=xlsx end-to-end integration (#344)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestExportDataXlsxIntegration:
    """
    Интеграционные тесты: export_data с --format=xlsx.

    Celery-задача запускается синхронно (через side_effect), чтобы проверить
    реальный xlsx-вывод без брокера.
    """

    def _run_export_sync(self, model: str, out_path, **extra_args):
        """Запускает команду и выполняет Celery-задачу синхронно."""
        from data_sync.tasks import run_export_job

        def _sync_delay(job_id):
            run_export_job(job_id)

        with patch("data_sync.tasks.run_export_job.delay", side_effect=_sync_delay):
            args = [
                "export_data",
                f"--model={model}",
                "--format=xlsx",
                f"--output={out_path}",
            ]
            for k, v in extra_args.items():
                args.append(f"--{k}={v}")
            call_command(*args, stdout=StringIO())

    def test_nodes_xlsx_file_is_created(self, node, tmp_path):
        """Экспорт узлов создаёт реальный xlsx-файл на диске."""
        out_path = tmp_path / "nodes_e2e.xlsx"
        self._run_export_sync("nodes", out_path)
        assert out_path.exists()

    def test_nodes_xlsx_contains_expected_row(self, node, tmp_path):
        """xlsx-файл содержит строку с данными созданного узла."""
        import openpyxl

        out_path = tmp_path / "nodes_row.xlsx"
        self._run_export_sync("nodes", out_path)

        wb = openpyxl.load_workbook(out_path)
        ws = wb.active

        from data_sync.exporters.network_nodes import NetworkNodeExporter

        exp = NetworkNodeExporter()
        name_col = exp.field_names.index("name") + 1
        names = [ws.cell(row, name_col).value for row in range(2, ws.max_row + 1)]
        assert node.name in names

    def test_nodes_xlsx_has_correct_headers(self, node, tmp_path):
        """Первая строка xlsx соответствует field_names NetworkNodeExporter."""
        import openpyxl

        out_path = tmp_path / "nodes_hdr_e2e.xlsx"
        self._run_export_sync("nodes", out_path)

        wb = openpyxl.load_workbook(out_path)
        ws = wb.active

        from data_sync.exporters.network_nodes import NetworkNodeExporter

        exp = NetworkNodeExporter()
        headers = [ws.cell(1, col + 1).value for col in range(len(exp.field_names))]
        assert headers == exp.field_names

    def test_nodes_xlsx_export_job_marked_done(self, node, tmp_path):
        """После выполнения задачи ExportJob получает статус DONE."""
        out_path = tmp_path / "nodes_done.xlsx"
        self._run_export_sync("nodes", out_path)

        job = ExportJob.objects.latest("id")
        assert job.status == ExportJob.Status.DONE
        assert job.records_exported == 1

    def test_products_xlsx_file_is_created(self, node, category, tmp_path):
        """Экспорт товаров создаёт реальный xlsx-файл на диске."""
        from network.models import Product

        Product.objects.create(
            name="Интеграционный Товар",
            model="IT-1",
            release_date="2024-03-15",
            network_node=node,
            category=category,
            sku="SKU-IT-1",
            price="9990.00",
        )
        out_path = tmp_path / "products_e2e.xlsx"
        self._run_export_sync("products", out_path)
        assert out_path.exists()

    def test_products_xlsx_contains_expected_row(self, node, category, tmp_path):
        """xlsx-файл товаров содержит строку с данными созданного товара."""
        import openpyxl

        from network.models import Product

        Product.objects.create(
            name="Интеграционный Товар",
            model="IT-1",
            release_date="2024-03-15",
            network_node=node,
            category=category,
            sku="SKU-IT-1",
            price="9990.00",
        )
        out_path = tmp_path / "products_row.xlsx"
        self._run_export_sync("products", out_path)

        wb = openpyxl.load_workbook(out_path)
        ws = wb.active

        from data_sync.exporters.products import ProductExporter

        exp = ProductExporter()
        name_col = exp.field_names.index("name") + 1
        names = [ws.cell(row, name_col).value for row in range(2, ws.max_row + 1)]
        assert "Интеграционный Товар" in names
