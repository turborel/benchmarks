#!/bin/bash
# The steps that build Turborel VERSION from source, printed, or run with
# --run. The release tag is vVERSION; TURBOREL_COMMIT names a commit
# instead. The Rust toolchain is the one the repository pins.
#   install.sh VERSION [--run]
set -euo pipefail
V=${1:?version}; REF=${TURBOREL_COMMIT:-v$V}
steps() {
cat <<STEPS
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain none
. "\$HOME/.cargo/env"
git clone https://github.com/turborel/turborel.git "\$HOME/turborel"
cd "\$HOME/turborel" && git checkout $REF
cargo build --release --locked -p turboreld -p turborel-cli
echo "export TURBOREL_BIN=\$HOME/turborel/target/release TURBOREL_SRC=\$HOME/turborel"
STEPS
}
# The steps run from an argument, not a pipe, so no step reads the rest of
# them as its input.
if [ "${2:-}" = --run ]; then bash -euo pipefail -c "$(steps)"; else steps; fi
