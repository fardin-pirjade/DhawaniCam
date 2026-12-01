# Interactive web demo

`index.html` is a single self-contained page that runs DhwaniCam's beamforming in the browser.

- Drag a sound source; double-click to add one (up to four).
- Switch algorithm (delay-and-sum, MVDR, CLEAN-SC), frequency band and microphone layout.
- Try **4×4 grid + 8–14 kHz + Delay+sum** to see the grating lobes that the optimised layout avoids.

Open the file directly in a browser, or enable GitHub Pages (Settings → Pages → Deploy from branch `main`, folder `/root`) and visit `https://fardin-pirjade.github.io/DhawaniCam/web/`.

`index.src.html` is the template; `index.html` is built from it with the microphone positions from `hardware/mic_positions.json` inserted.
