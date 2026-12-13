# Source this file to put Quarto (from the conda env) on PATH:
#   . scripts/qenv.sh
# The conda env's activate.d scripts set QUARTO_* variables that a plain
# PATH change would miss.
E="${WEBSITE_ENV:-$HOME/anaconda3/envs/bombarelylab-website}"
for f in "$E"/etc/conda/activate.d/*.sh; do [ -f "$f" ] && . "$f"; done
export PATH="$E/bin:$PATH"

# conda-forge dart-sass >= 1.105 needs macOS 14; on older macOS use the
# upstream standalone 1.87.0 (the version Quarto 1.8 bundles), installed in
# $E/opt/dart-sass — see README "Local setup".
if [ -x "$E/opt/dart-sass/sass" ]; then
  export QUARTO_DART_SASS="$E/opt/dart-sass/sass"
fi

# Inside a macOS sandbox that forbids `sysctl`, Quarto's launcher cannot
# detect the CPU and aborts. The conda activate.d scripts already pin deno
# and deno_dom, so we can call deno directly, exactly as the launcher does.
if ! /usr/sbin/sysctl -n machdep.cpu.brand_string >/dev/null 2>&1; then
  _shim="${TMPDIR:-/tmp}/quarto-shim"
  mkdir -p "$_shim/home"
  cat > "$_shim/quarto" <<SHIM
#!/bin/bash
export QUARTO_BIN_PATH="$E/bin"
export HOME="$_shim/home"   # sandbox: ~/Library is not writable
export DENO_DOM_PLUGIN="\$QUARTO_DENO_DOM"
export DENO_TLS_CA_STORE=system,mozilla
export DENO_NO_UPDATE_CHECK=1
exec "\$QUARTO_DENO" run --unstable-ffi --unstable-kv --no-config --no-lock \\
  --cached-only --allow-all --no-check \\
  --v8-flags=--enable-experimental-regexp-engine,--max-old-space-size=8192,--max-heap-size=8192 \\
  "$E/bin/quarto.js" "\$@"
SHIM
  chmod +x "$_shim/quarto"
  export PATH="$_shim:$PATH"
fi
