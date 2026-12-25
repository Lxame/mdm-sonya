import type {
  AnalyticsSummary,
  CategoryTreeNode,
  CubeCell,
  Customer,
  Employee,
  EtlRunResult,
  IssueType,
  NotificationItem,
  OrderDetail,
  OrderIssue,
  OrderSummary,
  PaymentMethod,
  PaymentStatus,
  PickupDashboard,
  PickupOrderItem,
  Product,
  QuarterlyPoint,
  Store,
  TopCategory,
} from '../types';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!res.ok) {
    let message = `Ошибка HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') {
        message = data.detail;
      } else if (Array.isArray(data.detail) && data.detail.length > 0) {
        message = data.detail.map((d: { msg?: string }) => d.msg || '').join('; ');
      }
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(res.status, message);
  }

  if (res.status === 204) {
    return undefined as unknown as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Auth
  login: (login: string, password: string) =>
    request<{ access_token: string; employee: Employee }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ action: 'login', login, password }),
    }),
  logout: () => request<{ status: string }>('/api/auth/logout', { method: 'POST' }),
  me: () => request<Employee>('/api/auth/me'),

  // Directories
  getStores: () => request<Store[]>('/api/stores'),
  getEmployees: (params?: { store_id?: number; role?: string }) => {
    const qs = new URLSearchParams();
    if (params?.store_id) qs.set('store_id', String(params.store_id));
    if (params?.role) qs.set('role', params.role);
    const s = qs.toString();
    return request<Employee[]>(`/api/employees${s ? `?${s}` : ''}`);
  },
  getCustomers: () => request<Customer[]>('/api/customers'),

  // Products
  getProducts: (params?: { category?: string; sub_category?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.category) qs.set('category', params.category);
    if (params?.sub_category) qs.set('sub_category', params.sub_category);
    if (params?.search) qs.set('search', params.search);
    const s = qs.toString();
    return request<Product[]>(`/api/products${s ? `?${s}` : ''}`);
  },
  getCategoryTree: () => request<CategoryTreeNode>('/api/products/categories'),
  createProduct: (body: {
    sku: string;
    name: string;
    category: string;
    sub_category: string;
    price: number;
    stock_qty: number;
  }) =>
    request<Product>('/api/products', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  updateProductStock: (productId: number, stock_qty: number) =>
    request<Product>(`/api/products/${productId}/stock`, {
      method: 'PATCH',
      body: JSON.stringify({ stock_qty }),
    }),

  // Orders (Ф1-Ф6)
  getOrders: (params?: { status?: string; search?: string; store_id?: number }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set('status', params.status);
    if (params?.search) qs.set('search', params.search);
    if (params?.store_id) qs.set('store_id', String(params.store_id));
    const s = qs.toString();
    return request<OrderSummary[]>(`/api/orders${s ? `?${s}` : ''}`);
  },
  getOrder: (id: number) => request<OrderDetail>(`/api/orders/${id}`),
  createOrder: (body: {
    order_number: string;
    store_id: number;
    customer_id?: number;
    customer?: { full_name: string; phone: string; email?: string };
    payment_method: PaymentMethod;
    payment_status: PaymentStatus;
    items: { product_id: number; quantity: number }[];
    auto_reserve?: boolean;
  }) =>
    request<OrderDetail>('/api/orders', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  deleteOrder: (id: number) => request<void>(`/api/orders/${id}`, { method: 'DELETE' }),
  reserveOrder: (id: number) => request<OrderDetail>(`/api/orders/${id}/reserve`, { method: 'POST' }),
  assignPicker: (id: number, picker_id: number) =>
    request<OrderDetail>(`/api/orders/${id}/assign-picker`, {
      method: 'POST',
      body: JSON.stringify({ picker_id }),
    }),
  pickItem: (orderId: number, itemId: number, picked_quantity: number) =>
    request<OrderDetail>(`/api/orders/${orderId}/items/${itemId}`, {
      method: 'PATCH',
      body: JSON.stringify({ picked_quantity }),
    }),
  scanPickSku: (orderId: number, sku: string, picked_quantity: number) =>
    request<OrderDetail>(`/api/orders/${orderId}/pick`, {
      method: 'POST',
      body: JSON.stringify({ sku, picked_quantity }),
    }),
  completePicking: (id: number) =>
    request<OrderDetail>(`/api/orders/${id}/complete-picking`, { method: 'POST' }),
  reportIssue: (id: number, issue_type: IssueType, description: string) =>
    request<OrderDetail>(`/api/orders/${id}/issues`, {
      method: 'POST',
      body: JSON.stringify({ issue_type, description }),
    }),
  extendStorage: (id: number, reason?: string) =>
    request<OrderDetail>(`/api/orders/${id}/extend`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
  confirmPayment: (id: number) =>
    request<OrderDetail>(`/api/orders/${id}/confirm-payment`, { method: 'POST' }),
  issueOrder: (id: number, pickup_code: string, order_number?: string) =>
    request<OrderDetail>(`/api/orders/${id}/issue`, {
      method: 'POST',
      body: JSON.stringify({ pickup_code, order_number }),
    }),
  cancelOrder: (id: number, reason?: string) =>
    request<OrderDetail>(`/api/orders/${id}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  // Pickup (Screen 2)
  getPickupDashboard: (search?: string) => {
    const qs = new URLSearchParams();
    if (search) qs.set('search', search);
    const s = qs.toString();
    return request<PickupDashboard>(`/api/pickup${s ? `?${s}` : ''}`);
  },
  issueByNumberAndCode: (order_number: string, pickup_code: string) =>
    request<OrderDetail>('/api/pickup/issue', {
      method: 'POST',
      body: JSON.stringify({ order_number, pickup_code }),
    }),
  checkExpiredOrders: () =>
    request<{ cancelled_count: number; cancelled_orders: string[] }>('/api/pickup/check-expired', {
      method: 'POST',
    }),

  // Issues & Notifications (Screen 4)
  getIssues: (params?: { is_resolved?: boolean; issue_type?: string }) => {
    const qs = new URLSearchParams();
    if (params?.is_resolved !== undefined) qs.set('is_resolved', String(params.is_resolved));
    if (params?.issue_type) qs.set('issue_type', params.issue_type);
    const s = qs.toString();
    return request<OrderIssue[]>(`/api/issues${s ? `?${s}` : ''}`);
  },
  resolveIssue: (issueId: number, retry_reserve: boolean, comment?: string) =>
    request<OrderIssue>(`/api/issues/${issueId}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ retry_reserve, comment }),
    }),
  getNotifications: (params?: { status?: string; notification_type?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set('status', params.status);
    if (params?.notification_type) qs.set('notification_type', params.notification_type);
    const s = qs.toString();
    return request<NotificationItem[]>(`/api/notifications${s ? `?${s}` : ''}`);
  },
  dispatchNotifications: () =>
    request<{ dispatched_count: number }>('/api/notifications/dispatch', { method: 'POST' }),

  // Analytics OLAP (Screen 5)
  getAnalyticsSummary: (year: number) => request<AnalyticsSummary>(`/api/analytics/summary?year=${year}`),
  getAnalyticsQuarterly: (year: number) => request<QuarterlyPoint[]>(`/api/analytics/quarterly?year=${year}`),
  getTopCategories: (year: number, limit = 5) =>
    request<TopCategory[]>(`/api/analytics/top-categories?year=${year}&limit=${limit}`),
  getCubeCell: (category: string, region: string, year: number, month: number) => {
    const qs = new URLSearchParams({
      category,
      region,
      year: String(year),
      month: String(month),
    });
    return request<CubeCell>(`/api/analytics/cube-cell?${qs.toString()}`);
  },
  getExpiringRegistry: () => request<PickupOrderItem[]>('/api/analytics/expiring?hours=24'),
  runEtl: () => request<EtlRunResult>('/api/analytics/etl/run', { method: 'POST' }),
};

export function formatMoney(val: string | number): string {
  const num = typeof val === 'string' ? Number(val) : val;
  if (Number.isNaN(num)) return '0 ₽';
  return new Intl.NumberFormat('ru-RU', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(num) + ' ₽';
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}
