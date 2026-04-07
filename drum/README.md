# Pocket Drums

A minimal USB gamepad → drum machine using Python + pygame.

## Requirements

```
pip install pygame
```

## Run

```
cd drum
python drum.py
```

On startup the script prints your controller name and a numbered button list, e.g.:

```
Controller: USB Gamepad
Buttons   : 10

Button index list (press to identify):
  [ 0]  kick.wav
  [ 1]  snare.wav
  [ 2]  hihat.wav
  ...
```

## Swapping sounds

Edit the `SOUND_MAP` dict near the top of `drum.py`:

```python
SOUND_MAP = {
    0: "kick.wav",      # button index → filename in ./sounds/
    1: "snare.wav",
    ...
    ("hat", 0, (0,  1)): "hihat.wav",   # d-pad up
    ("hat", 0, (0, -1)): "kick.wav",    # d-pad down
    ("hat", 0, (-1, 0)): "snare.wav",   # d-pad left
    ("hat", 0, ( 1, 0)): "tom.wav",     # d-pad right
}
```

Drop any `.wav` file into `sounds/` and reference it by filename.
Buttons not in the map are silently ignored.

## D-pad hat values

| Direction | Tuple    |
|-----------|----------|
| Up        | (0,  1)  |
| Down      | (0, -1)  |
| Left      | (-1, 0)  |
| Right     | (1,  0)  |
| Neutral   | (0,  0)  |

## Latency tuning

The pre-init buffer is set to **256 samples** (~5 ms at 44100 Hz).
If you hear crackle, raise it to 512 in `drum.py`:

```python
pygame.mixer.pre_init(44100, -16, 2, 512)
```
