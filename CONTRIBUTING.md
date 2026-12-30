# Contributing

## Test on an iPhone

Nothing that ships in the app or in the Windows part is merged until it has run on an iPhone. Tests and the simulator do not replace this: a change whose tests passed left the Steam menu invisible.

In the pull request, name the iPhone and iOS version and say what you saw. Run at least:

- Steam starts and the library draws.
- The Steam menu and the Quick Access menu open.
- The Store, Library, Downloads and Settings pages draw.
- For the Windows part, or anything a game touches: a game starts and quits, and another starts after it.
- What your change fixes or adds. If you cannot make it happen on the device, say so.

Changes to documents, tests or the developer-only web runtime (`fexwasm/`) need no device.

Without an iPhone, open the pull request anyway and say so. A maintainer runs these before merging.
