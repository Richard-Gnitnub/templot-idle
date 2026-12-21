"""Compare the 566d PE subsystem setting only. No Pascal source is compiled."""

from pathlib import Path
import struct
import tempfile

import measure


DURATION = 20
GUI_SHA = "7339fd86bd3438af51469b5ba6b49c190c4ed5eb5be0968f691baa124666de2c"
# Zero-based offset in the reviewed, unsigned 566d executable only.
SUBSYSTEM_OFFSET = 220


def win64_subsystem(image):
    """Read the Windows subsystem field in the PE32+ optional header."""
    if len(image) < 64 or image[:2] != b"MZ":
        raise ValueError("Missing DOS header")
    pe = struct.unpack_from("<I", image, 0x3C)[0]
    optional = pe + 24
    if (pe < 64 or optional + 70 > len(image)
            or image[pe:pe + 4] != b"PE\0\0"
            or struct.unpack_from("<H", image, pe + 4)[0] != 0x8664
            or struct.unpack_from("<H", image, optional)[0] != 0x20B):
        raise ValueError("Expected a Win64 PE32+ executable")
    size = struct.unpack_from("<H", image, pe + 20)[0]
    if size < 70 or optional + size > len(image):
        raise ValueError("Truncated PE header")
    return struct.unpack_from("<H", image, optional + 68)[0]


def prepare_pair(original):
    """Create a disposable sibling file and verify both identities before launch."""
    measure.verify(original, measure.EXE_SHA)
    image = original.read_bytes()
    if win64_subsystem(image) != 3 or image[SUBSYSTEM_OFFSET] != 3:
        raise ValueError("Expected the 566d console executable")
    gui = original.with_name("temporary-gui.exe")
    with gui.open("xb") as output:
        output.write(image[:SUBSYSTEM_OFFSET] + b"\x02" + image[SUBSYSTEM_OFFSET + 1:])
    measure.verify(gui, GUI_SHA)
    changed = gui.read_bytes()
    if (win64_subsystem(changed) != 2 or changed[SUBSYSTEM_OFFSET] != 2
            or changed[:SUBSYSTEM_OFFSET] != image[:SUBSYSTEM_OFFSET]
            or changed[SUBSYSTEM_OFFSET + 1:] != image[SUBSYSTEM_OFFSET + 1:]):
        raise ValueError("Expected just the console-to-GUI subsystem byte to change")
    measure.verify(original, measure.EXE_SHA)
    print("Verified 566d copies. Only byte 220 differs (console 3, GUI 2).", flush=True)
    return [
        ("console-1", original, measure.EXE_SHA, "standard"),
        ("gui-1", gui, GUI_SHA, "standard"),
        ("gui-2", gui, GUI_SHA, "standard"),
        ("console-2", original, measure.EXE_SHA, "standard"),
    ]


def main():
    measure.require_hosted()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        original = measure.prepare(Path(temp).resolve())
        cases = prepare_pair(original)
        measure.report(cases, "Windows subsystem only. Same 566d program, one byte changed "
                       "on a temporary copy. No Pascal rebuild. Default launch flags for both.",
                       DURATION)


if __name__ == "__main__":
    main()
