# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for VaultAgent executables
# Build: pyinstaller vaultagent.spec
# Output: dist/vault-agent-server/, dist/vault-agent-cli/

block_cipher = None


# Server executable — includes heavy deps
a = Analysis(
    ['src/vaultagent/cli/server.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        'litellm',
        'sentence_transformers',
        'duckdb',
        'watchdog',
        'starlette',
        'uvicorn',
        'dotenv',
        'numpy',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

server_exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='vault-agent-server',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
)

server_coll = COLLECT(
    server_exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='vault-agent-server',
)


# Client executable — minimal deps
b = Analysis(
    ['src/vaultagent/cli/client.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['litellm', 'sentence_transformers', 'numpy', 'duckdb', 'watchdog'],
    noarchive=False,
)

pyz2 = PYZ(b.pure)

client_exe = EXE(
    pyz2,
    b.scripts,
    [],
    exclude_binaries=True,
    name='vault-agent-cli',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
)

client_coll = COLLECT(
    client_exe,
    b.binaries,
    b.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='vault-agent-cli',
)
