#!/bin/sh
# A mounted volume starts out owned by root: hand it to the app user, then run the server as that user.
set -e
mkdir -p "$MI_DATA_DIR"
chown -R app:app "$MI_DATA_DIR"
exec setpriv --reuid=app --regid=app --init-groups env HOME=/home/app python -m mockweb
