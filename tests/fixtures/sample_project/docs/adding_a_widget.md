# Adding a Widget

Step-by-step guide for adding a new widget to the pipeline.

## Stage 1 — Register the widget

### 1.1 Add to config

Add the widget name to `src/feeds/widget_store.py`:

```python
WIDGETS = ["foo", "bar", "new_widget"]
```

### 1.2 Verify data

```python
import widget_store
print(widget_store.count("new_widget"))
```

## Stage 2 — Train the model

### 2.1 Run trainer

```bash
python -m src.models.widget_trainer --widget new_widget
```

### 2.2 Check accuracy

Accuracy must exceed 0.80 before promoting to production.

## Known limitations and gotchas

- Always dry-run before writing: `--dry-run` flag prevents DB writes
- Use 5-year history minimum; shorter periods collapse the training window

## Full checklist

```
[ ] Widget registered in WIDGETS list
[ ] Data verified (count > 1000 rows)
[ ] Trainer run and accuracy >= 0.80
[ ] Dry-run completed successfully
[ ] Promoted to production
```
