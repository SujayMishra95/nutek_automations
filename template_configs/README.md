# Template configurations

Place an optional JSON file here named after a DXF file.

Example: `GC-105 CANE CHOPPER DT. 18.12.2026.json`

```json
{
  "name": "GC-105 Cane Chopper",
  "fields": [
    {
      "key": "project_code",
      "label": "Project Code",
      "type": "text",
      "default": "KPSFL-KN-24-25-26",
      "prefix": "PROJECT CODE:-"
    }
  ],
  "replacements": {
    "OLD EXACT TEXT": "NEW TEXT"
  }
}
```
