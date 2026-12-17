from pydantic import BaseModel


class SalespersonPerformanceItem(BaseModel):
    salesperson_id: str
    salesperson_name: str
    sales_count: int
    revenue_paise: int
    leads_assigned: int
    leads_converted: int


class AnalyticsDashboardOut(BaseModel):
    total_vehicles: int
    available_vehicles: int
    reserved_vehicles: int
    sold_vehicles: int
    new_inventory_count: int
    used_inventory_count: int
    total_customers: int
    new_enquiries: int
    converted_leads: int
    monthly_sales_count: int
    revenue_paise: int
    gross_profit_paise: int | None = None
    pending_payments_paise: int
    ageing_buckets: dict[str, int]
    salesperson_performance: list[SalespersonPerformanceItem]
