#!/bin/sh
# Item 7: authors, tracked bytecode and commit messages since the approval tag.
# Usage: sh git_hygiene.sh REPOSITORY. Reads only; takes no lock.
export GIT_OPTIONAL_LOCKS=0
cd "$1" || exit 1
range=approved/stage0-plan..HEAD
echo "head: $(git rev-parse HEAD) on $(git branch --show-current)"
echo "commits in $range: $(git rev-list --count $range), merges: $(git rev-list --count --merges $range)"
echo "author | committer:"
git log $range --format='%an <%ae> | %cn <%ce>' | sort | uniq -c
echo "commits whose author or committer name is not 'Rucha Agashe':"
git log $range --format='%h %ad %an | %cn | %s' --date=iso | grep -v ' Rucha Agashe | Rucha Agashe | '
echo "tracked __pycache__ or .pyc now: $(git ls-files | grep -c -E '__pycache__|\.pyc$')"
echo "such a path in any commit of the range: $(git log $range --name-only --format= | grep -c -E '__pycache__|\.pyc$')"
echo "non-empty trailers in the range: $(git log $range --format='%(trailers)' | grep -c .)"
echo "message lines with a word for an assistant:"
git log $range --format='%h %B' | grep -n -i -E 'claude|anthropic|co-authored|\bAI\b|assistant|\bagents?\b|\bLLM\b|gpt|copilot|generated with|sonnet|opus|\bbot\b'
echo "tags:"
git for-each-ref refs/tags --format='%(refname) %(objecttype) %(taggername) %(creatordate:iso)'
echo "files changed between 383b8f8 and HEAD:"
git diff --stat 383b8f8 HEAD | tail -3
echo "session record files of Stage 1 modified, deleted or renamed after they were added:"
git log --diff-filter=MDR --name-status --format='%h %s' -- 'records/stage1/[klp][0-9]-[0-9]' | grep -c .
echo "ledger lines removed by any commit:"
for c in $(git log --format=%h -- records/ledger.csv); do git show "$c" --format= --numstat -- records/ledger.csv | cut -f2; done | sort | uniq -c
echo "working tree changes (git status --short):"
git status --short | grep -c .
