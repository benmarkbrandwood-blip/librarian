# Database Schema

## 1. widget_store table

| Column | Type | Description |
|---|---|---|
| id | INTEGER | Primary key |
| name | TEXT | Widget name |
| value | REAL | Measured value |

## 2. metrics table

| Column | Type | Description |
|---|---|---|
| widget_id | INTEGER | Foreign key to widget_store |
| score | REAL | Model score |
| created_at | TEXT | ISO timestamp |
