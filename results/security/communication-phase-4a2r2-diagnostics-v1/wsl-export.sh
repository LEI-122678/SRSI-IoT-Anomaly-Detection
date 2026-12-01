set -euo pipefail
umask 077
native=$(cat "$1/wsl-native-path.txt")
dest="$1/wsl-export"
mkdir "$dest"
for name in diagnostics pilot; do
    if test -d "$native/$name"; then cp -R "$native/$name" "$dest/$name"; fi
done
if test -d "$native/consolidated"; then
    cp -R "$native/consolidated" "$dest/consolidated"
elif test -d "$native/scientific"; then
    cp -R "$native/scientific" "$dest/scientific-interrupted"
fi
