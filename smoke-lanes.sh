#!/bin/sh
# Host-only harness for Git and Docker management. Project actions only via lane exec.
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
tmp=$(cd "$tmp" && pwd -P)
export FLEET_LANE_HOME="$tmp/state"
export FLEET_WORKSPACE_HOME="$tmp/workspaces"
repo="$tmp/repo"
echo "Test resources under $tmp"
git init -q "$repo"
git -C "$repo" config user.name "Fleet Test"
git -C "$repo" config user.email "fixture@example.org"
git -C "$repo" commit --allow-empty -qm baseline
base=$(git -C "$repo" rev-parse HEAD)
for t in ONE TWO; do
    echo "{\"approved\":true,\"base\":\"$base\",\"ticket\":\"$t\",\"repo\":\"$repo\"}" > "$tmp/$t.json"
done
id() { sed -n 's/^{"id": "\([^"]*\)".*/\1/p'; }
if ./lane.py start "$repo" ONE unapproved; then exit 1; fi
a=$(./lane.py start "$repo" ONE a --approval "$tmp/ONE.json" | id)
b=$(./lane.py start "$repo" ONE b --approval "$tmp/ONE.json" | id)
c=$(./lane.py start "$repo" TWO c --approval "$tmp/TWO.json" | id)
e=$(./lane.py start "$repo" TWO queued --approval "$tmp/TWO.json" | id)
printf ' ' >> "$tmp/TWO.json"
d=$(./lane.py start "$repo" TWO review --read-only | id)
./lane.py status "$d" | grep -q '"status": "queued"'
./lane.py exec "$a" -- sh -ec 'test ! -S /var/run/docker.sock; echo a > a'
printf 'b\n' | ./lane.py exec "$a" -- sh -ec 'cat > streamed; grep -q b streamed'
./lane.py exec "$b" -- sh -ec 'test ! -e a; echo b > b'
if ./lane.py exec "$c" -- sh -ec 'echo c > c; exit 7'; then exit 1; fi
./lane.py status "$e" | grep -q "Approval changed"
printf '{"approved":true,"base":"%s","ticket":"TWO","repo":"%s"}\n' "$base" "$repo" > "$tmp/TWO.json"
./lane.py status "$c" | grep -q '"status": "failed"'
./lane.py exec "$d" -- sh -ec 'test ! -e c; ! touch cannot-write'
./lane.py finish "$d" >/dev/null
./lane.py retry "$e" >/dev/null
./lane.py integrate "$e" >/dev/null
./lane.py retry "$c" >/dev/null
./lane.py exec "$c" -- test -f c
for lane in "$a" "$b" "$c"; do ./lane.py integrate "$lane" >/dev/null; done
fixture() {
    ticket=$1
    head=$(git -C "$repo" rev-parse "refs/heads/fleet/$ticket")
    workspace="$FLEET_WORKSPACE_HOME/$(basename "$repo")/$ticket"
    mkdir -p "$workspace"
    printf passed > "$workspace/tests.log"
    printf reviewed > "$workspace/review.md"
    python3 progress.py configure "$repo" "$ticket" --ui no --tdd no
    python3 progress.py evidence "$repo" "$ticket" "$head" tests tests.log --verdict pass
    python3 progress.py evidence "$repo" "$ticket" "$head" review review.md --independent --verdict ready
}
fixture ONE
v=$(./lane.py start "$repo" ONE verify --read-only --approval "$tmp/ONE.json" | id)
./lane.py verify "$v" -- sh -ec 'test -f a; test -f b; test ! -f c' >/dev/null
fixture TWO
v=$(./lane.py start "$repo" TWO verify --read-only --approval "$tmp/TWO.json" | id)
./lane.py verify "$v" -- sh -ec 'test -f c; test ! -f a' >/dev/null
test "$(git -C "$repo" rev-parse HEAD)" = "$base"
test "$(git -C "$repo" worktree list | wc -l | tr -d ' ')" = 1
test -z "$(git -C "$repo" branch --list 'fleet-lane/*')"
for lane in "$a" "$b" "$c" "$d" "$e" "$v"; do
    ./lane.py status "$lane" | grep -q '"status": "cleaned"'
    test -z "$(docker ps -aq --filter "label=dev.fleet.lane=$lane")"
done
rm -rf "$tmp"
echo "Fleet lane smoke passed"
