# Starts Holo Island with Windows: puts a "Holo Island" shortcut in your Startup folder. Delete that shortcut to undo.
import os, sys
import comtypes.client

here = os.path.dirname(os.path.abspath(__file__))
pythonw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
startup = os.path.join(os.environ['APPDATA'], r'Microsoft\Windows\Start Menu\Programs\Startup')
sh = comtypes.client.CreateObject('WScript.Shell', dynamic=True)
s = sh.CreateShortcut(os.path.join(startup, 'Holo Island.lnk'))
s.TargetPath = pythonw if os.path.exists(pythonw) else sys.executable
s.Arguments = f'"{os.path.join(here, "holo_island.pyw")}"'
s.WorkingDirectory = here
s.Description = 'Holo Island'
s.Save()
print('Holo Island will start with Windows. (Shortcut: ' + os.path.join(startup, 'Holo Island.lnk') + ')')
