# Contributing

Bug reports, fixes and ideas are welcome. For anything bigger than a fix, open an issue first, so nobody writes something that doesn't fit.

## Set up

Needs Python 3.12 or newer; Node is only used to check the scripts.

```bash
make install    # .venv with everything the shared code and its tests need
make test       # tests and linter
make preview    # the pages in a browser, without building an app
```

[How it is built](README.md#how-it-is-built) says which file does what. The Linux app runs with `make desktop`; the README also says what the Android app needs.

## Changes

- Run `make test` before you open a pull request. GitHub runs the same tests, and builds the Android app.
- Add a test for what you fix or add. Tests use made-up data and never ask a platform for anything.
- Try it in an app, too, if it changes what people see. Say in the pull request which one you used.
- Keep the look: black, one accent of white, Inter and JetBrains Mono.
- Add a line to `CHANGELOG.md` when people will notice the change.

## What doesn't fit

- Getting around private accounts, or anything else that an account can't see on the platform itself.
- Pretending to be somebody else, solving captchas, or many accounts at once.
- A hosted version. Satchel runs on the device of the person who uses it.
- Asking platforms for more, or faster, than a person needs. The pauses between requests are there on purpose.

## Never post your cookies

Cookies and data exports give access to your account or say a lot about you. Keep them out of issues, pull requests, screenshots, logs and tests.

## License

What you contribute is published under the [GPL, version 2](LICENSE), like the rest.
