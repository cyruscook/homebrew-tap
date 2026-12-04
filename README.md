# Cyruscook Tap

## How do I install these formulae?

`brew install cyruscook/tap/<formula>`

Or `brew tap cyruscook/tap` and then `brew install <formula>`.

Or, in a `brew bundle` `Brewfile`:

```ruby
tap "cyruscook/tap"
brew "<formula>"
```

## Quanta

Install the free local CLI with `brew install cyruscook/tap/quanta-cli`. The existing `quanta` formula includes both the CLI and stdio MCP. Both formulae provide the `quanta` command, so choose one installation.

## CloudCover

Install the CloudCover CLI with `brew install cyruscook/tap/cloudcover`.
Run `cloudcover --help` to see its usage.

Autobump publication setup and recovery: [dedicated publisher App](docs/autobump-app.md).

## Documentation

`brew help`, `man brew` or check [Homebrew's documentation](https://docs.brew.sh).
