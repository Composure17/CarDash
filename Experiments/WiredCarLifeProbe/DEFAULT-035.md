# hondaplay 0.3.5

Default wired projection is 1920x720 H.264 at 30 FPS, as requested after the HU
reported this CarLife projection size. 1920x1080 and 1280x720 remain selectable.
Preference V2 starts at the wide default instead of inheriting the previous
test's 1080p default. Subsequent explicit selections persist. Missing or invalid
selections use the same wide fallback in the UI and native receiver. The source
descriptor and audio routing behavior from 0.3.4 are retained.
