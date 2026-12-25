export type EmployeeRole = 'admin' | 'store_manager' | 'picker' | 'stock_specialist';
export type PaymentMethod = 'prepaid' | 'on_pickup';
export type PaymentStatus = 'pending' | 'paid' | 'failed' | 'refunded';
export type OrderStatus =
  | 'registered'
  | 'awaiting_picking'
  | 'requires_decision'
  | 'picking'
  | 'ready_for_pickup'
  | 'expired'
  | 'issued'
  | 'cancelled';
export type ReserveStatus = 'reserved' | 'failed' | 'released' | 'completed';
export type IssueType = 'out_of_stock' | 'stock_discrepancy' | 'damaged' | 'mismatch' | 'reserve_failed';
export type NotificationStatus = 'planned' | 'sent' | 'failed';

export interface Store {
  id: number;
  store_code: string;
  name: string;
  address: string;
  city: string;
  is_active: boolean;
}

export interface Employee {
  id: number;
  store_id: number | null;
  full_name: string;
  login: string;
  role: EmployeeRole;
  is_active: boolean;
  store?: {
    id: number;
    store_code: string;
    name: string;
    city: string;
  } | null;
}

export interface Customer {
  id: number;
  full_name: string;
  phone: string;
  email: string | null;
}

export interface Product {
  id: number;
  sku: string;
  name: string;
  category: string;
  sub_category: string;
  price: string;
  stock_qty: number;
}

export interface CategoryTreeNode {
  name: string;
  level: number;
  product_count: number;
  children: CategoryTreeNode[];
}

export interface OrderItem {
  id: number;
  order_id: number;
  product_id: number;
  quantity: number;
  unit_price: string;
  picked_quantity: number;
  is_picked: boolean;
  product?: Product | null;
}

export interface Reservation {
  id: number;
  order_id: number;
  external_reserve_id: string | null;
  status: ReserveStatus;
  attempt_count: number;
  created_at: string;
  updated_at: string;
}

export interface OrderIssue {
  id: number;
  order_id: number;
  order_number?: string | null;
  reported_by: number;
  reporter_name?: string | null;
  issue_type: IssueType;
  description: string;
  is_resolved: boolean;
  created_at: string;
  resolved_at: string | null;
}

export interface OrderStatusHistory {
  id: number;
  order_id: number;
  old_status: OrderStatus | null;
  new_status: OrderStatus;
  changed_at: string;
  comment: string | null;
}

export interface NotificationItem {
  id: number;
  order_id: number;
  order_number?: string | null;
  customer_name?: string | null;
  customer_phone?: string | null;
  notification_type: string;
  status: NotificationStatus;
  planned_at: string;
  sent_at: string | null;
}

export interface OrderSummary {
  id: number;
  order_number: string;
  store_id: number;
  store_code?: string | null;
  store_name?: string | null;
  customer_id: number;
  customer_name?: string | null;
  customer_phone?: string | null;
  picker_id: number | null;
  picker_name?: string | null;
  pickup_code: string;
  payment_method: PaymentMethod;
  payment_status: PaymentStatus;
  status: OrderStatus;
  created_at: string;
  ready_at: string | null;
  storage_expires_at: string | null;
  is_extended: boolean;
  issued_at: string | null;
  cancelled_at: string | null;
  total_amount: string;
  items_count: number;
  picked_items_count: number;
  unresolved_issues_count: number;
  latest_reserve_id?: string | null;
  latest_reserve_status?: ReserveStatus | null;
}

export interface OrderDetail extends OrderSummary {
  store: Store;
  customer: Customer;
  picker: Employee | null;
  items: OrderItem[];
  reservations: Reservation[];
  issues: OrderIssue[];
  status_history: OrderStatusHistory[];
  notifications: NotificationItem[];
}

export interface PickupOrderItem {
  id: number;
  order_number: string;
  store_code: string;
  store_name: string;
  customer_name: string;
  customer_phone: string;
  pickup_code: string;
  payment_method: PaymentMethod;
  payment_status: PaymentStatus;
  status: OrderStatus;
  ready_at: string | null;
  storage_expires_at: string | null;
  is_extended: boolean;
  total_amount: string;
  storage_badge: 'Готов' | 'Истекает' | 'Просрочен';
  hours_left: number | null;
}

export interface PickupDashboard {
  ready_count: number;
  expiring_24h_count: number;
  issued_today_count: number;
  orders: PickupOrderItem[];
}

export interface AnalyticsSummary {
  year: number;
  year_revenue: string;
  prev_year_revenue: string;
  yoy_growth_pct: number | null;
  picked_qty_year: number;
  items_count_year: number;
  avg_picking_minutes: number;
  total_revenue_all: string;
  total_items_all: number;
  issued_orders_all: number;
  cancelled_orders_all: number;
}

export interface QuarterlyPoint {
  quarter: number;
  label: string;
  revenue: string;
  picked_qty: number;
  items_count: number;
}

export interface TopCategory {
  category_name: string;
  revenue: string;
  picked_qty: number;
  issue_rate_pct: number;
}

export interface CubeCell {
  category_name: string;
  region_name: string;
  calendar_year: number;
  month_number: number;
  items_count: number;
  picked_qty: number;
  avg_picking_min: number;
  revenue_rub: string;
}

export interface EtlRunResult {
  facts_loaded: number;
  closed_orders_count: number;
  total_revenue: string;
}
