# Nutek Drawing Generator

A desktop application that generates print-ready PDF drawings or modified DXF files from reusable master templates.

## Run from source

```bat
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

The application opens a local browser UI. It does not expose any public server.

## Add a master template

1. Place a `.dxf` file in `master_data\`.
2. Restart the application.
3. The template appears in the dropdown automatically.

When distributing the EXE, place each additional `.dxf` file in a `master_data`
folder beside `NuTeckDrawingGenerator.exe`. Optional template JSON configuration
files may be placed in a `template_configs` folder beside the EXE.

An optional JSON file can be placed in `template_configs\` using the DXF filename stem as the name.
Template configuration files define custom form fields and exact text replacements.

## Build the Windows EXE

Run `build_exe.bat`. The standalone executable is created at:

`dist\NuTeckDrawingGenerator.exe`

## Drawing format

PDF is the default output format and is rendered as a print-ready vector PDF.
DXF is also available for editable CAD output. Native DWG template
reading/writing requires a licensed DWG conversion tool or another CAD
automation library.
