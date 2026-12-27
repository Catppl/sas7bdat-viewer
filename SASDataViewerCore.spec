# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all


pyreadstat_datas, pyreadstat_binaries, pyreadstat_hiddenimports = collect_all("pyreadstat")
pandas_datas, pandas_binaries, pandas_hiddenimports = collect_all("pandas")
xlsxwriter_datas, xlsxwriter_binaries, xlsxwriter_hiddenimports = collect_all("xlsxwriter")
regex_datas, regex_binaries, regex_hiddenimports = collect_all("regex")

core_excludes = [
    "jinja2",
    "statsmodels",
    "clinical_data_viewer.controllers.analysis_controller",
    "clinical_data_viewer.controllers.analysis",
    "clinical_data_viewer.ui.analysis_panel",
    "clinical_data_viewer.statistics",
    "clinical_data_viewer.ui.settings_dialog",
    "clinical_data_viewer.integrations.p21",
    "clinical_data_viewer.ae_table",
    "clinical_data_viewer.baseline_characteristics",
    "clinical_data_viewer.categorical",
    "clinical_data_viewer.change_from_baseline",
    "clinical_data_viewer.efficacy_categorical",
    "clinical_data_viewer.efficacy_continuous",
    "clinical_data_viewer.listing",
    "clinical_data_viewer.proc_means",
    "clinical_data_viewer.proc_means_vertical",
    "clinical_data_viewer.rule_based",
    "clinical_data_viewer.shift_table",
    "clinical_data_viewer.codegen.configuration",
    "clinical_data_viewer.codegen.r",
    "clinical_data_viewer.codegen.sas.generator",
    "clinical_data_viewer.codegen.sas.ae_table_generator",
    "clinical_data_viewer.codegen.sas.ae_worst_grade_generator",
    "clinical_data_viewer.codegen.sas.baseline_characteristics_generator",
    "clinical_data_viewer.codegen.sas.categorical_generator",
    "clinical_data_viewer.codegen.sas.change_from_baseline_generator",
    "clinical_data_viewer.codegen.sas.efficacy_categorical_generator",
    "clinical_data_viewer.codegen.sas.efficacy_continuous_generator",
    "clinical_data_viewer.codegen.sas.listing_generator",
    "clinical_data_viewer.codegen.sas.proc_means_generator",
    "clinical_data_viewer.codegen.sas.proc_means_vertical_generator",
    "clinical_data_viewer.codegen.sas.rule_based_generator",
    "clinical_data_viewer.codegen.sas.shift_table_generator",
    "clinical_data_viewer.ui.ae_table_builder",
    "clinical_data_viewer.ui.baseline_characteristics_builder",
    "clinical_data_viewer.ui.categorical_builder",
    "clinical_data_viewer.ui.change_from_baseline_builder",
    "clinical_data_viewer.ui.efficacy_categorical_builder",
    "clinical_data_viewer.ui.efficacy_continuous_builder",
    "clinical_data_viewer.ui.listing_builder",
    "clinical_data_viewer.ui.proc_means_builder",
    "clinical_data_viewer.ui.proc_means_vertical_builder",
    "clinical_data_viewer.ui.rule_based_builder",
    "clinical_data_viewer.ui.shift_table_builder",
    "clinical_data_viewer.ui.table_shell_gallery",
    "clinical_data_viewer.table_artifacts",
]

a = Analysis(
    ["run_core.py"],
    pathex=[],
    binaries=pyreadstat_binaries + pandas_binaries + xlsxwriter_binaries + regex_binaries,
    datas=pyreadstat_datas + pandas_datas + xlsxwriter_datas + regex_datas + [
        ("assets/SASDataViewer.ico", "assets"),
        ("docs/viewer-user-guide.md", "docs"),
    ],
    hiddenimports=(
        pyreadstat_hiddenimports
        + pandas_hiddenimports
        + xlsxwriter_hiddenimports
        + regex_hiddenimports
        + ["scipy.optimize", "scipy.stats"]
    ),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=core_excludes + ["tkinter", "matplotlib", "notebook", "IPython"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SASDataViewer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=["assets/SASDataViewer.ico"],
)

bundle = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="SASDataViewer-Core",
)
