# Credits

ImpresRehab builds on work others shared. Thank you.

| Project | What we used | Licence |
|---|---|---|
| [rick51231/motorola-battery-reader](https://github.com/rick51231/motorola-battery-reader) | The wiring idea, chip identification and read sequence. Its dumps are our test and sample data, in `testdata/` | MIT |
| [rick51231/node-dmr-lib](https://github.com/rick51231/node-dmr-lib) | The decoding of battery records. `impres.py` and `web/core.js` are derived from it | MIT |
| [roman885-85/motorola-impres-battery-reader-esp32](https://github.com/roman885-85/motorola-impres-battery-reader-esp32) | Its documented findings on checksums, the copied header, reset behaviour and safe write order, and its dump archive for checking ours | No licence given, so none of its code or dumps are included here |
| [OneWire](https://github.com/PaulStoffregen/OneWire) by Jim Studt, Paul Stoffregen and others | 1-Wire library, included in the release files | [Permissive](licenses/OneWire.txt) |
| [Arduino core for ESP32](https://github.com/espressif/arduino-esp32) by Espressif | Board support, web server, storage and networking, included in the release files | [LGPL-2.1](licenses/LGPL-2.1.txt) |
| [ESP-IDF](https://github.com/espressif/esp-idf) by Espressif and others | The chip's system software, included in the release files | [Apache-2.0](licenses/Apache-2.0.txt), with [other parts](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/COPYRIGHT.html) under their own licences |

Code and documents were written by Claude (Anthropic), directed and tested on real hardware by [SteelMistGrey](https://github.com/SteelMistGrey).

The release files contain code from the projects above under their own licences. You can rebuild them with your own versions of those libraries by running `make_release.sh`.

## Licence for the rick51231 projects

> The MIT License (MIT)
> 
> Copyright (c) 2022 rick51231
> 
> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
> 
> The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software.
> 
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.