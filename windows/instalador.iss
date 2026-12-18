; Instalador do Assistente de Sessão (Inno Setup 6).
; Compilado pelo GitHub Actions: iscc windows\instalador.iss

#define NomeApp "Assistente de Sessão"
#define VersaoApp GetEnv("APP_VERSION")
#if VersaoApp == ""
  #undef VersaoApp
  #define VersaoApp "0.1.0"
#endif

[Setup]
AppId={{6F3A2C5E-8B1D-4F7A-9C2E-4D5B7A1E9F30}
AppName={#NomeApp}
AppVersion={#VersaoApp}
DefaultDirName={localappdata}\Programs\AssistenteDeSessao
DefaultGroupName={#NomeApp}
DisableProgramGroupPage=yes
; Instala só para o usuário atual: não pede senha de administrador.
PrivilegesRequired=lowest
OutputDir=..\build\saida
OutputBaseFilename=AssistenteDeSessao-Setup
SetupIconFile=..\build\bundle\icone.ico
UninstallDisplayIcon={app}\icone.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar um atalho na área de trabalho"
Name: "ollama"; Description: "Instalar o Ollama, que escreve os rascunhos (download de cerca de 1 GB)"; Check: not OllamaInstalado
Name: "gpu"; Description: "Usar a placa de vídeo NVIDIA na transcrição (download de cerca de 1 GB)"; Check: TemNvidia

[Files]
Source: "..\build\bundle\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#NomeApp}"; Filename: "{app}\iniciar.bat"; IconFilename: "{app}\icone.ico"; Flags: runminimized
Name: "{autoprograms}\{#NomeApp} (acesso pelo celular no Wi-Fi)"; Filename: "{app}\iniciar-celular.bat"; IconFilename: "{app}\icone.ico"
Name: "{autodesktop}\{#NomeApp}"; Filename: "{app}\iniciar.bat"; IconFilename: "{app}\icone.ico"; Tasks: desktopicon; Flags: runminimized

[Run]
Filename: "{app}\python\python.exe"; Parameters: "-m pip install --no-warn-script-location -r ""{app}\app\requirements-gpu.txt"""; StatusMsg: "Instalando suporte à placa NVIDIA (pode demorar)..."; Tasks: gpu; Flags: runhidden
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\instalar-ollama.ps1"""; StatusMsg: "Baixando e instalando o Ollama (pode demorar)..."; Tasks: ollama; Flags: runhidden
Filename: "{app}\iniciar.bat"; Description: "Abrir o {#NomeApp} agora"; Flags: postinstall nowait skipifsilent shellexec runminimized

[Code]
function OllamaInstalado: Boolean;
begin
  Result := FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe'));
end;

function TemNvidia: Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\nvidia-smi.exe'))
         or RegKeyExists(HKLM, 'SOFTWARE\NVIDIA Corporation\Global');
end;
