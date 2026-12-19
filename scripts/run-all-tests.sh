#!/usr/bin/env bash

export TEST_DOCKER_IMAGE="alpine:latest"

test_status=0

for project in jobs/* libs/*; do
  [ -f "$project/pyproject.toml" ] || continue

  if find "$project/tests" -type f -name "test_*.py" -print -quit | grep -q .; then
    if ! uv run --project "$project" --locked pytest -sv "$project/tests"; then
      test_status=1
    fi
  fi
done

exit "$test_status"

