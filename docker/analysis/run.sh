#!/bin/sh
set -eu

# Only read committed files. Never build inside the supplied checkouts.
checkout() {
    source="/sources/$1"
    if [ ! -d "$source/.git" ]; then
        echo "Set MAJORDOMO_SOURCE and ZITA_SOURCE in .env to authorised local Git clones. See docs/setup.md." >&2
        exit 2
    fi
    dest="/tmp/$1"
    git init -q "$dest"
    git -C "$dest" -c "safe.directory=$source/.git" -c "safe.directory=$source" \
        fetch -q --depth=1 --no-tags "$source" "$2" || {
        echo "Cannot fetch $1 revision $2 from the supplied checkout." >&2
        exit 2
    }
    git -C "$dest" checkout -q --detach "$2"
}
checkout majordomo 8ab12c4a1ac1d3c23e861f5ca9951e6cd3848115
checkout Zita 0f479da2b43830195d4d4ae4a805f75e48e636c9
mvn --batch-mode --no-transfer-progress -f "$ZITA_SOURCE/pom.xml" verify
exec python -B integration_feasibility/task2/scripts/collect_results.py
