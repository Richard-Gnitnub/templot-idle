"""Compare a direct launch with Lazarus F9 using prebuilt Windows targets."""

import re
import time
from xml.sax.saxutils import escape


def configure(ide, project, profile, debug, console):
    """The compiler must never rebuild the target. Keep the IDE profile private."""
    profile.mkdir()
    dest = str(ide).replace('/', '\\')
    env = (ide / 'environmentoptions.xml').read_text()
    env = env.replace('%LazDir%', escape(dest)).replace(
        '%FpcBinDir%', escape(dest) + r'\fpc\3.2.2\bin\x86_64-win64')
    env = env.replace('%Temp%', escape(str(profile)))
    (profile / 'environmentoptions.xml').write_text(env)
    (project / 'launch.lpr').write_text('program launch;\nbegin\nend.\n')
    (project / 'launch.lpi').write_text(fr"""<?xml version="1.0" encoding="UTF-8"?>
<CONFIG>
  <ProjectOptions>
    <Version Value="12"/>
    <General><SessionStorage Value="None"/><Title Value="LaunchTest"/></General>
    <BuildModes><Item Name="Default" Default="True"/></BuildModes>
    <RunParams><FormatVersion Value="2"/></RunParams>
    <Units><Unit><Filename Value="launch.lpr"/><IsPartOfProject Value="True"/></Unit></Units>
  </ProjectOptions>
  <CompilerOptions>
    <Version Value="11"/>
    <Target><Filename Value="templot_5.exe"/></Target>
    <Linking>
      <Debugging>
        <RunWithoutDebug Value="{not debug}"/>
        <DebugInfoType Value="dsDwarf3"/>
      </Debugging>
      <Options><Win32><GraphicApplication Value="{not console}"/></Win32></Options>
    </Linking>
    <CompileReasons Run="False" Compile="False" Build="False"/>
  </CompilerOptions>
</CONFIG>
""")
    for name, key in [('anchordocking', 'AnchorDock'), ('dockedformeditor', 'DockedDesigner')]:
        (profile / (name + 'options.xml')).write_text(
            f'<CONFIG><DoneAskUserEnable{key} Value="True"/></CONFIG>')


IDE_SHA = "88b8e09601af80228f67b44261288711e80556fe1703e33585c88b66d3aabe59"
FPC = "fpc/3.2.2"
BIN = FPC + "/bin/x86_64-win64"
RTL = FPC + "/units/x86_64-win64/rtl"
MODES = ("direct", "ide", "debug")
INPUT_MODES = ("ide-console", "ide-nul", "direct-console", "direct-nul")


def hidden_cases(root, gui, console):
    """Repeat F9 in reverse order. The direct controls bypass Lazarus."""
    return [(f"{build}-{route}-parent-{device}-{trial}", root / (build + ".exe"),
             console if build == "console" else gui, f"{route}-{device}")
            for build, route, trial, devices in [
                ("gui", "ide", 1, ("console", "nul")),
                ("gui", "ide", 2, ("nul", "console")),
                ("gui", "direct", 1, ("console", "nul")),
                ("console", "direct", 1, ("nul", "console"))]
            for device in devices]


def check_parent(records, route, device):
    """Only accept hidden launch and sampling evidence for the requested input."""
    expected = [b"PROBE stage=console-hidden", b"PROBE stage=input-" + device.encode()]
    edges = ["f9", "start", "end"] if route == "ide" else ["start", "end"]
    if records[:2] != expected or len(records) != 2 + len(edges):
        raise ValueError("Missing or mismatched parent console setup")
    checks = {}
    for edge, line in zip(edges, records[2:], strict=True):
        match = re.fullmatch(rb"PARENT (f9|start|end) 1 (-1|0|1) (-1|0|1)", line)
        if not match or match[1].decode() != edge:
            raise ValueError("Missing or visible parent console")
        # -1 means not applicable or the console process list was unavailable.
        checks[edge] = {"ide": int(match[2]), "templot": int(match[3])}
    return {"device": device, "hidden": True, "attached": checks}


def cases(root, gui, console):
    """Repeat the GUI comparisons in reverse, with two console controls in between."""
    return [(f"{build}-{mode}-{n}", root / (build + ".exe"),
             console if build == "console" else gui, mode)
            for build, n, modes in [("gui", 1, MODES), ("console", 1, MODES[:2]),
                                    ("gui", 2, reversed(MODES))]
            for mode in modes]


def verify_route(log, mode):
    """Cross-check Windows' debugger flag against Lazarus' own launch log."""
    plain = b"[TMainIDE.DoRunProjectWithoutDebug] ExeCmdLine="
    debug = b"[TMainIDE.DoRunProjectWithDebug] Debugger=TFpDebugDebugger"
    if (mode not in MODES or (mode == "ide" and b"templot_5.exe" not in log.lower())
            or log.count(plain) != int(mode == "ide")
            or log.count(debug) != int(mode == "debug")
            or (mode == "direct" and log)):
        raise ValueError("Launch method did not match the IDE log")


def retire_sample(root, label):
    """Keep each run's data separate while reusing the exact same empty path."""
    current = root / "current"
    if current.is_dir():
        for attempt in range(11):
            try:
                current.rename(root / label)
                return
            except PermissionError:  # A Windows file handle may still be closing.
                if attempt == 10:
                    raise
                time.sleep(0.2)
