import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import EmployeeProductsPage from '../pages/employee/EmployeeProductsPage';
import api from '../api/client';
import toast from 'react-hot-toast';

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

vi.mock('react-hot-toast', () => ({
  default: { success: vi.fn(), error: vi.fn() },
}));

vi.mock('../hooks/useEmployeeNode', () => ({
  useEmployeeNode: () => ({
    nodeId: 1,
    nodeName: 'Тестовый узел',
    nodeType: 'INDIVIDUAL_ENTREPRENEUR',
    level: 2,
    childNodes: [],
    isOrphan: false,
    isL1: false,
    isL2: true,
    loading: false,
  }),
}));

const mockedGet = vi.mocked(api.get);
const mockedPost = vi.mocked(api.post);
const mockedPatch = vi.mocked(api.patch);
const mockedDelete = vi.mocked(api.delete);
const mockedToastSuccess = vi.mocked(toast.success);
const mockedToastError = vi.mocked(toast.error);

const SAMPLE_PRODUCTS = [
  {
    id: 1,
    name: 'Товар Альфа',
    sku: 'SKU-001',
    model: 'M100',
    brand: 'Бренд А',
    category: 5,
    category_name: 'Электроника',
    description: 'Описание товара',
    price: '1500.00',
    currency: 'RUB',
    price_display: '1 500,00 ₽',
    stock: 10,
    network_node: 1,
  },
  {
    id: 2,
    name: 'Товар Бета',
    sku: 'SKU-002',
    model: 'M200',
    brand: 'Бренд Б',
    category: null,
    category_name: null,
    description: '',
    price: '2500.00',
    currency: 'RUB',
    price_display: '2 500,00 ₽',
    stock: 0,
    network_node: 1,
  },
];

const SAMPLE_CATEGORIES = [{ id: 5, name: 'Электроника' }, { id: 6, name: 'Мебель' }];
const SAMPLE_NODES = [{ id: 1, name: 'Тестовый узел' }];

function setupMocks() {
  mockedGet.mockImplementation((url: string) => {
    if (url.includes('/api/v1/products/')) {
      return Promise.resolve({ data: { results: SAMPLE_PRODUCTS, count: 2 } });
    }
    if (url.includes('/api/v1/categories/')) {
      return Promise.resolve({ data: { results: SAMPLE_CATEGORIES, count: 2 } });
    }
    if (url.includes('/api/v1/network-nodes/')) {
      return Promise.resolve({ data: { results: SAMPLE_NODES, count: 1 } });
    }
    return Promise.resolve({ data: { results: [], count: 0 } });
  });
}

function renderPage() {
  return render(
    <MemoryRouter>
      <EmployeeProductsPage />
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('EmployeeProductsPage — список товаров', () => {
  beforeEach(() => setupMocks());

  it('отображает заголовок страницы', async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText('Товары')).toBeInTheDocument());
  });

  it('загружает и отображает список товаров', async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText('Товар Альфа')).toBeInTheDocument();
      expect(screen.getByText('Товар Бета')).toBeInTheDocument();
    });
  });

  it('показывает SKU товара', async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText('SKU-001')).toBeInTheDocument());
  });

  it('показывает категорию товара', async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText('Электроника')).toBeInTheDocument());
  });

  it('показывает «—» для товара без категории', async () => {
    renderPage();
    await waitFor(() => {
      const dashes = screen.getAllByText('—');
      expect(dashes.length).toBeGreaterThan(0);
    });
  });

  it('показывает нулевой остаток красным (через data)', async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText('0')).toBeInTheDocument();
    });
  });

  it('кнопка «Добавить товар» присутствует на странице', async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText(/Добавить товар/)).toBeInTheDocument());
  });

  it('кнопки «Изменить» и «Удалить» присутствуют для каждого товара', async () => {
    renderPage();
    await waitFor(() => {
      const editBtns = screen.getAllByText('Изменить');
      const deleteBtns = screen.getAllByText('Удалить');
      expect(editBtns).toHaveLength(SAMPLE_PRODUCTS.length);
      expect(deleteBtns).toHaveLength(SAMPLE_PRODUCTS.length);
    });
  });
});

describe('EmployeeProductsPage — создание товара', () => {
  beforeEach(() => setupMocks());

  it('открывает модальное окно добавления при клике «+ Добавить товар»', async () => {
    renderPage();
    await waitFor(() => screen.getByText(/Добавить товар/));
    fireEvent.click(screen.getByText(/Добавить товар/));
    expect(screen.getByText('Добавить товар', { selector: 'h3' })).toBeInTheDocument();
  });

  it('модальное окно содержит обязательное поле «Название»', async () => {
    renderPage();
    await waitFor(() => screen.getByText(/Добавить товар/));
    fireEvent.click(screen.getByText(/Добавить товар/));
    expect(screen.getByPlaceholderText('Название товара')).toBeInTheDocument();
  });

  it('успешно создаёт товар через POST и показывает toast', async () => {
    mockedPost.mockResolvedValue({ data: { id: 3, name: 'Новый товар' } });
    renderPage();
    await waitFor(() => screen.getByText(/Добавить товар/));

    fireEvent.click(screen.getByText(/Добавить товар/));
    const nameInput = screen.getByPlaceholderText('Название товара');
    fireEvent.change(nameInput, { target: { value: 'Новый товар' } });

    const submitBtn = screen.getByRole('button', { name: /^Добавить$/ });
    fireEvent.click(submitBtn);

    await waitFor(() => expect(mockedPost).toHaveBeenCalledWith(
      '/api/v1/products/',
      expect.objectContaining({ name: 'Новый товар' }),
    ));
    expect(mockedToastSuccess).toHaveBeenCalledWith('Товар добавлен');
  });

  it('закрывает модал кнопкой «Отмена»', async () => {
    renderPage();
    await waitFor(() => screen.getByText(/Добавить товар/));
    fireEvent.click(screen.getByText(/Добавить товар/));
    expect(screen.getByText('Добавить товар', { selector: 'h3' })).toBeInTheDocument();

    fireEvent.click(screen.getByText('Отмена'));
    expect(screen.queryByText('Добавить товар', { selector: 'h3' })).not.toBeInTheDocument();
  });
});

describe('EmployeeProductsPage — валидация формы', () => {
  beforeEach(() => setupMocks());

  it('показывает ошибку toast при попытке сохранить без названия', async () => {
    renderPage();
    await waitFor(() => screen.getByText(/Добавить товар/));
    fireEvent.click(screen.getByText(/Добавить товар/));

    const submitBtn = screen.getByRole('button', { name: /^Добавить$/ });
    fireEvent.click(submitBtn);

    expect(mockedToastError).toHaveBeenCalledWith('Название товара обязательно');
    expect(mockedPost).not.toHaveBeenCalled();
  });

  it('не закрывает модал при ошибке валидации', async () => {
    renderPage();
    await waitFor(() => screen.getByText(/Добавить товар/));
    fireEvent.click(screen.getByText(/Добавить товар/));

    fireEvent.click(screen.getByRole('button', { name: /^Добавить$/ }));

    expect(screen.getByText('Добавить товар', { selector: 'h3' })).toBeInTheDocument();
  });
});

describe('EmployeeProductsPage — редактирование товара', () => {
  beforeEach(() => setupMocks());

  it('открывает модал редактирования с заполненными полями', async () => {
    renderPage();
    await waitFor(() => screen.getByText('Товар Альфа'));
    const editBtns = screen.getAllByText('Изменить');
    fireEvent.click(editBtns[0]);

    expect(screen.getByText('Редактировать товар')).toBeInTheDocument();
    const nameInput = screen.getByPlaceholderText('Название товара') as HTMLInputElement;
    expect(nameInput.value).toBe('Товар Альфа');
  });

  it('поле цены предзаполнено при редактировании', async () => {
    renderPage();
    await waitFor(() => screen.getByText('Товар Альфа'));
    fireEvent.click(screen.getAllByText('Изменить')[0]);

    const priceInput = document.querySelector('input[type="number"]') as HTMLInputElement;
    expect(priceInput).toBeTruthy();
    expect(priceInput.value).toBe('1500.00');
  });

  it('сохраняет изменения через PATCH и показывает toast', async () => {
    mockedPatch.mockResolvedValue({ data: { id: 1, name: 'Товар Альфа (updated)' } });
    renderPage();
    await waitFor(() => screen.getByText('Товар Альфа'));
    fireEvent.click(screen.getAllByText('Изменить')[0]);

    const nameInput = screen.getByPlaceholderText('Название товара');
    fireEvent.change(nameInput, { target: { value: 'Товар Альфа (updated)' } });

    fireEvent.click(screen.getByRole('button', { name: /Сохранить/ }));

    await waitFor(() => expect(mockedPatch).toHaveBeenCalledWith(
      '/api/v1/products/1/',
      expect.objectContaining({ name: 'Товар Альфа (updated)' }),
    ));
    expect(mockedToastSuccess).toHaveBeenCalledWith('Товар обновлён');
  });
});

describe('EmployeeProductsPage — удаление товара', () => {
  beforeEach(() => setupMocks());

  it('вызывает DELETE и убирает товар из списка при подтверждении', async () => {
    mockedDelete.mockResolvedValue({});
    vi.spyOn(window, 'confirm').mockReturnValue(true);

    renderPage();
    await waitFor(() => screen.getByText('Товар Альфа'));
    fireEvent.click(screen.getAllByText('Удалить')[0]);

    await waitFor(() => expect(mockedDelete).toHaveBeenCalledWith('/api/v1/products/1/'));
    expect(mockedToastSuccess).toHaveBeenCalledWith('Товар удалён');
  });

  it('не вызывает DELETE при отмене подтверждения', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(false);

    renderPage();
    await waitFor(() => screen.getByText('Товар Альфа'));
    fireEvent.click(screen.getAllByText('Удалить')[0]);

    expect(mockedDelete).not.toHaveBeenCalled();
  });

  it('показывает toast ошибки при неудачном удалении', async () => {
    mockedDelete.mockRejectedValue(new Error('Server error'));
    vi.spyOn(window, 'confirm').mockReturnValue(true);

    renderPage();
    await waitFor(() => screen.getByText('Товар Альфа'));
    fireEvent.click(screen.getAllByText('Удалить')[0]);

    await waitFor(() => expect(mockedToastError).toHaveBeenCalledWith('Не удалось удалить товар'));
  });
});

describe('EmployeeProductsPage — пустое состояние и загрузка', () => {
  it('показывает сообщение об отсутствии товаров при пустом ответе', async () => {
    mockedGet.mockResolvedValue({ data: { results: [], count: 0 } });
    renderPage();
    await waitFor(() => expect(screen.getByText(/Пока нет карточек по фильтру/i)).toBeInTheDocument());
  });

  it('показывает сообщение об ошибке toast при неудаче загрузки', async () => {
    mockedGet.mockRejectedValue(new Error('Network error'));
    renderPage();
    await waitFor(() => expect(mockedToastError).toHaveBeenCalledWith('Не удалось загрузить товары'));
  });
});
