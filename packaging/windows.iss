#ifndef AppVersion
  #error AppVersion must be defined
#endif
#ifndef BundleDir
  #error BundleDir must be defined
#endif
[Setup]
AppId={{85F6E605-02AE-4F3F-A9AF-E787D9077E54}
AppName=ChauffAssistant Server
AppVersion={#AppVersion}
VersionInfoVersion={#FileVersion}
AppPublisher=Les Chauffagistes
DefaultDirName={autopf}\ChauffAssistant
DefaultGroupName=ChauffAssistant
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
OutputDir=..\artifacts\distribution
OutputBaseFilename=ChauffAssistant-{#AppVersion}-windows-x64
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
CloseApplicationsFilter=chauffassistant-status.exe
RestartApplications=yes
UsePreviousTasks=yes
UninstallDisplayIcon={app}\chauffassistant.exe
[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Dirs]
Name: "{commonappdata}\ChauffAssistant"; Permissions: admins-full system-full
[Tasks]
Name: "serverstartup"; Description: "Lancer le serveur ChauffAssistant au démarrage de Windows"; GroupDescription: "Démarrage automatique :"
Name: "traystartup"; Description: "Afficher l’icône d’état à l’ouverture de session"; GroupDescription: "Démarrage automatique :"
[Icons]
Name: "{group}\Ouvrir ChauffAssistant"; Filename: "http://localhost:5173"
Name: "{group}\État de ChauffAssistant"; Filename: "{app}\chauffassistant-status.exe"
Name: "{commonstartup}\ChauffAssistant"; Filename: "{app}\chauffassistant-status.exe"; Tasks: traystartup
[Run]
Filename: "{sys}\icacls.exe"; Parameters: """{commonappdata}\ChauffAssistant"" /setowner *S-1-5-18 /T /C"; Flags: runhidden waituntilterminated
Filename: "{sys}\sc.exe"; Parameters: "create ChauffAssistant binPath= ""\""{app}\chauffassistant.exe\"" --windows-service"" start= {code:ServiceStartMode} DisplayName= ""ChauffAssistant Server"""; Flags: runhidden waituntilterminated
Filename: "{sys}\sc.exe"; Parameters: "config ChauffAssistant binPath= ""\""{app}\chauffassistant.exe\"" --windows-service"" start= {code:ServiceStartMode}"; Flags: runhidden waituntilterminated
Filename: "{sys}\sc.exe"; Parameters: "failure ChauffAssistant reset= 86400 actions= restart/5000/restart/15000/restart/30000"; Flags: runhidden waituntilterminated
Filename: "{sys}\sc.exe"; Parameters: "start ChauffAssistant"; Flags: runhidden waituntilterminated
Filename: "{app}\chauffassistant-status.exe"; Description: "Afficher l’état de ChauffAssistant"; Flags: postinstall nowait skipifsilent runasoriginaluser
Filename: "http://localhost:5173"; Description: "Ouvrir ChauffAssistant"; Flags: shellexec postinstall skipifsilent runasoriginaluser
[UninstallRun]
Filename: "{sys}\sc.exe"; Parameters: "stop ChauffAssistant"; Flags: runhidden waituntilterminated; RunOnceId: "StopService"
Filename: "{sys}\sc.exe"; Parameters: "delete ChauffAssistant"; Flags: runhidden waituntilterminated; RunOnceId: "DeleteService"
[Code]
function ServiceStartMode(Param: String): String;
begin
  if WizardIsTaskSelected('serverstartup') then Result := 'auto'
  else Result := 'demand';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var ResultCode: Integer; I: Integer;
begin
  Result := '';
  Exec(ExpandConstant('{sys}\sc.exe'), 'stop ChauffAssistant', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  { Give the supervisor and its children time to release installed files. }
  for I := 1 to 15 do Sleep(1000);
end;
