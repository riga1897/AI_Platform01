"""
Тесты Celery-задач data_sync: run_import_job и run_export_job.

Задачи вызываются напрямую (без брокера), используя .apply() или прямой вызов,
чтобы тесты работали без Redis.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from data_sync.models import ExportJob, ImportJob

# ---------------------------------------------------------------------------
# run_import_job
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestRunImportJob:
    def test_happy_path_nodes(self, tmp_path: Path) -> None:
        """Успешный импорт узлов: статус DONE, счётчики обновлены."""
        from data_sync.tasks import run_import_job

        csv_file = tmp_path / "nodes.csv"
        csv_file.write_text(
            textwrap.dedent("""\
                name,node_type,email,country,city,street,house_number,debt,supplier_name
                ТестЗавод,FACTORY,test@factory.ru,Россия,Москва,ул. Тестовая,1,0,
            """),
            encoding="utf-8",
        )

        job = ImportJob.objects.create(
            file_name=csv_file.name,
            model_name="nodes",
            file_format="csv",
            import_mode="upsert",
            status=ImportJob.Status.PENDING,
        )

        result = run_import_job(job.pk, str(csv_file))

        job.refresh_from_db()
        assert job.status == ImportJob.Status.DONE
        assert job.records_created == 1
        assert job.completed_at is not None
        assert result["status"] == "done"
        assert result["created"] == 1

    def test_happy_path_products(self, tmp_path: Path) -> None:
        """Успешный импорт товаров: статус DONE, товар создан в БД."""
        from data_sync.tasks import run_import_job
        from network.models import Category, NetworkNode, Product

        node = NetworkNode.objects.create(
            name="УзелТаскТест",
            node_type=NetworkNode.NodeType.FACTORY,
            email="task@node.ru",
            country="Россия",
            city="Омск",
            street="ул. Задач",
            house_number="1",
        )
        category = Category.objects.create(name="Тест", slug="test-task-cat")

        csv_file = tmp_path / "products.csv"
        csv_file.write_text(
            textwrap.dedent(f"""\
                name,model,release_date,network_node_name,category_name,description,brand,sku,price,currency,stock
                Таск Товар,TT-1,2024-01-01,{node.name},{category.name},Описание,TestBrand,SKU-TT-1,5990.00,RUB,10
            """),
            encoding="utf-8",
        )

        job = ImportJob.objects.create(
            file_name=csv_file.name,
            model_name="products",
            file_format="csv",
            import_mode="upsert",
            status=ImportJob.Status.PENDING,
        )

        result = run_import_job(job.pk, str(csv_file))

        job.refresh_from_db()
        assert job.status == ImportJob.Status.DONE
        assert job.completed_at is not None
        assert result["status"] == "done"
        assert Product.objects.filter(sku="SKU-TT-1").exists()

    def test_sets_running_then_done(self, tmp_path: Path, monkeypatch) -> None:
        """Задача устанавливает RUNNING в начале выполнения."""
        from data_sync.importers.network_nodes import NetworkNodeImporter
        from data_sync.tasks import run_import_job

        csv_file = tmp_path / "nodes.csv"
        csv_file.write_text(
            textwrap.dedent("""\
                name,node_type,email,country,city,street,house_number,debt,supplier_name
                Пром,FACTORY,prom@f.ru,Россия,Казань,ул. 1,1,0,
            """),
            encoding="utf-8",
        )

        job = ImportJob.objects.create(
            file_name=csv_file.name,
            model_name="nodes",
            file_format="csv",
            import_mode="upsert",
            status=ImportJob.Status.PENDING,
        )

        captured_status: list[str] = []
        original_import = NetworkNodeImporter.import_file

        def capture_status(self_inner, *args, **kwargs):
            job.refresh_from_db()
            captured_status.append(job.status)
            return original_import(self_inner, *args, **kwargs)

        monkeypatch.setattr(NetworkNodeImporter, "import_file", capture_status)

        run_import_job(job.pk, str(csv_file))

        assert ImportJob.Status.RUNNING in captured_status

    def test_failure_marks_job_failed(self, tmp_path: Path, monkeypatch) -> None:
        """Если импортёр бросает исключение, статус должен стать FAILED."""
        from data_sync.importers.network_nodes import NetworkNodeImporter
        from data_sync.tasks import run_import_job

        csv_file = tmp_path / "nodes.csv"
        csv_file.write_text("name\ntest", encoding="utf-8")

        job = ImportJob.objects.create(
            file_name=csv_file.name,
            model_name="nodes",
            file_format="csv",
            import_mode="upsert",
            status=ImportJob.Status.PENDING,
        )

        monkeypatch.setattr(NetworkNodeImporter, "import_file", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))

        result = run_import_job(job.pk, str(csv_file))

        job.refresh_from_db()
        assert job.status == ImportJob.Status.FAILED
        assert "boom" in job.errors
        assert job.completed_at is not None
        assert result["status"] == "failed"

    def test_job_not_found_returns_not_found(self) -> None:
        """Несуществующий job_id: задача возвращает not_found без исключения."""
        from data_sync.tasks import run_import_job

        result = run_import_job(999999, "/nonexistent/file.csv")

        assert result["status"] == "not_found"


# ---------------------------------------------------------------------------
# run_export_job
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestRunExportJob:
    def test_happy_path_nodes(self, tmp_path: Path) -> None:
        """Успешный экспорт узлов: файл создан, статус DONE."""
        from data_sync.tasks import run_export_job
        from network.models import NetworkNode

        NetworkNode.objects.create(
            name="ЭкспортТаск",
            node_type=NetworkNode.NodeType.FACTORY,
            email="exp@task.ru",
            country="Россия",
            city="Москва",
            street="ул. Экспорта",
            house_number="1",
        )

        out_path = tmp_path / "nodes.csv"
        job = ExportJob.objects.create(
            model_name="nodes",
            file_format="csv",
            output_path=str(out_path),
            status=ExportJob.Status.PENDING,
        )

        result = run_export_job(job.pk)

        job.refresh_from_db()
        assert job.status == ExportJob.Status.DONE
        assert job.records_exported == 1
        assert job.completed_at is not None
        assert out_path.exists()
        assert result["status"] == "done"
        assert result["records_exported"] == 1

    def test_happy_path_products_with_node_filter(self, tmp_path: Path) -> None:
        """Экспорт товаров с фильтром по узлу: только нужные товары."""
        from data_sync.tasks import run_export_job
        from network.models import Category, NetworkNode, Product

        node = NetworkNode.objects.create(
            name="ФильтрТаскУзел",
            node_type=NetworkNode.NodeType.FACTORY,
            email="flt@task.ru",
            country="Россия",
            city="СПб",
            street="пр. Невский",
            house_number="1",
        )
        other_node = NetworkNode.objects.create(
            name="ДругойТаскУзел",
            node_type=NetworkNode.NodeType.FACTORY,
            email="other@task.ru",
            country="Россия",
            city="СПб",
            street="пр. Невский",
            house_number="2",
        )
        cat = Category.objects.create(name="Тест Фильтр", slug="test-filter-task")
        Product.objects.create(
            name="Нужный",
            model="N-1",
            release_date="2024-01-01",
            network_node=node,
            category=cat,
            price="100",
        )
        Product.objects.create(
            name="Ненужный",
            model="NN-1",
            release_date="2024-01-01",
            network_node=other_node,
            price="200",
        )

        out_path = tmp_path / "products.csv"
        job = ExportJob.objects.create(
            model_name="products",
            file_format="csv",
            output_path=str(out_path),
            node_id_filter=node.pk,
            status=ExportJob.Status.PENDING,
        )

        result = run_export_job(job.pk)

        job.refresh_from_db()
        assert job.status == ExportJob.Status.DONE
        assert job.records_exported == 1
        assert result["records_exported"] == 1

    def test_sets_running_status(self, tmp_path: Path, monkeypatch) -> None:
        """Задача устанавливает RUNNING в начале выполнения."""
        from data_sync.exporters.network_nodes import NetworkNodeExporter
        from data_sync.tasks import run_export_job
        from network.models import NetworkNode

        NetworkNode.objects.create(
            name="РаннингТаск",
            node_type=NetworkNode.NodeType.FACTORY,
            email="run@task.ru",
            country="Россия",
            city="Омск",
            street="ул. Тест",
            house_number="1",
        )

        out_path = tmp_path / "nodes.csv"
        job = ExportJob.objects.create(
            model_name="nodes",
            file_format="csv",
            output_path=str(out_path),
            status=ExportJob.Status.PENDING,
        )

        captured_status: list[str] = []
        original_export = NetworkNodeExporter.export_to

        def capture_status(self_inner, *args, **kwargs):
            job.refresh_from_db()
            captured_status.append(job.status)
            return original_export(self_inner, *args, **kwargs)

        monkeypatch.setattr(NetworkNodeExporter, "export_to", capture_status)

        run_export_job(job.pk)

        assert ExportJob.Status.RUNNING in captured_status

    def test_failure_marks_job_failed(self, tmp_path: Path, monkeypatch) -> None:
        """Если экспортёр бросает исключение, статус должен стать FAILED."""
        from data_sync.exporters.network_nodes import NetworkNodeExporter
        from data_sync.tasks import run_export_job

        out_path = tmp_path / "nodes.csv"
        job = ExportJob.objects.create(
            model_name="nodes",
            file_format="csv",
            output_path=str(out_path),
            status=ExportJob.Status.PENDING,
        )

        monkeypatch.setattr(NetworkNodeExporter, "export_to", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("export boom")))

        result = run_export_job(job.pk)

        job.refresh_from_db()
        assert job.status == ExportJob.Status.FAILED
        assert "export boom" in job.errors
        assert job.completed_at is not None
        assert result["status"] == "failed"

    def test_job_not_found_returns_not_found(self) -> None:
        """Несуществующий job_id: задача возвращает not_found без исключения."""
        from data_sync.tasks import run_export_job

        result = run_export_job(999999)

        assert result["status"] == "not_found"
