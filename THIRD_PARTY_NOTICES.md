# Third-party notices

Foto Logger uses Qt for Python (PySide6), distributed under LGPLv3/GPLv3 or a
commercial Qt license. See <https://www.qt.io/licensing/open-source-lgpl-obligations>.

The macOS package includes separate `ffmpeg` and `ffprobe` executables from the
FFmpeg project. The pinned Martin Riedl 9.0.1 arm64 build enables GPL components
(including libx264), so that binary is GPLv2-or-later. Build provenance and source
instructions are published at <https://ffmpeg.martin-riedl.de/>; FFmpeg licensing
information is at <https://ffmpeg.org/legal.html>. Foto Logger invokes these
executables as separate processes and does not rename or obscure them.

Pillow, Flask, Werkzeug, pillow-heif, rawpy, LibRaw, ExifRead, NumPy, send2trash,
PyInstaller and their transitive dependencies retain their respective licenses.
Wheel metadata and license files are included by the Python packager where
supplied upstream.
