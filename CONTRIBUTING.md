# Contributing

Set up the project:

```
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

Run the tests:

```
python -m django test --settings=tests.settings
```

Before opening a pull request:

- Add tests for your change.
- Add a line to `CHANGELOG.md` if users will notice it.
- Keep commits small.
