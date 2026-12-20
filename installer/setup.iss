; Script de Instalador Inno Setup para Point Lanches
; =============================================================================

#define MyAppName "Point Lanches"
#define MyAppVersion "1.2.1"
#define MyAppPublisher "Point Lanches"
#define MyAppURL "https://github.com/johngregoryyy/Point-Lanches"
#define MyAppExeName "PointLanches.exe"

[Setup]
; Identificador exclusivo da aplicação
AppId={{8F12D783-A845-4DC3-810C-5D62B72E31F4}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={commonpf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
SourceDir=..
OutputDir=dist
OutputBaseFilename=PointLanches-Setup-v{#MyAppVersion}
SetupIconFile=assets\images.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
CloseApplications=yes
CloseApplicationsFilter=*.exe
RestartApplications=no
SetupLogging=yes

[Dirs]
Name: "{app}"; Permissions: users-full

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; Todos os arquivos da distribuição onedir gerada pelo PyInstaller (exclui explicitamente qualquer arquivo de banco SQLite)
Source: "dist\PointLanches\*"; DestDir: "{app}"; Excludes: "*.db,*.db-wal,*.db-shm"; Flags: ignoreversion recursesubdirs createallsubdirs
; Garantir a presença de todos os assets (ícone, loading gif, etc.) no diretório instalado
Source: "assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Point Lanches"; Filename: "{app}\PointLanches.exe"; IconFilename: "{app}\assets\images.ico"; Check: NotPublicShortcutExists
Name: "{autodesktop}\Point Lanches"; Filename: "{app}\PointLanches.exe"; IconFilename: "{app}\assets\images.ico"; Tasks: desktopicon; Check: NotPublicDesktopExists

[InstallDelete]
; Limpar executável e pasta interna da versão antiga antes de instalar a nova
Type: files; Name: "{app}\PointLanches.exe"
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\*.bat"
Type: files; Name: "{app}\*temp*.exe"

[Code]
// O banco em uso fica em %LOCALAPPDATA%\PointLanches\data e o instalador NUNCA o le, copia ou substitui.
// Bancos de versoes antigas na pasta do programa sao preservados; o proprio app os migra (database/db.py).

function NotPublicShortcutExists: Boolean;
begin
  // Evita atalhos duplicados no menu Iniciar se o atalho publico ja existir
  Result := not FileExists(ExpandConstant('{commonprograms}\Point Lanches.lnk'));
end;

function NotPublicDesktopExists: Boolean;
begin
  // Evita atalhos duplicados na Area de Trabalho se o atalho publico ja existir
  Result := not FileExists(ExpandConstant('{commondesktop}\Point Lanches.lnk'));
end;

procedure DeleteOldShortcuts;
begin
  // Remove atalhos antigos duplicados no Menu Iniciar e Desktop do usuario
  DeleteFile(ExpandConstant('{userdesktop}\Point Lanches.lnk'));
  DeleteFile(ExpandConstant('{userprograms}\Point Lanches.lnk'));
  DelTree(ExpandConstant('{userprograms}\Point Lanches'), True, True, True);
end;

procedure WipeAppDir;
var
  AppDir: String;
  FindRec: TFindRec;
  ItemPath, FileName: String;
begin
  AppDir := ExpandConstant('{app}');
  if DirExists(AppDir) then
  begin
    if FindFirst(AppDir + '\*', FindRec) then
    begin
      try
        repeat
          FileName := FindRec.Name;
          // Preserva o uninstaller e qualquer banco de dados antigo (point_lanches.db, -wal, -shm, .bak)
          if (FileName <> '.') and (FileName <> '..') and (Pos('unins', Lowercase(FileName)) <> 1)
            and (Pos('point_lanches', Lowercase(FileName)) <> 1) then
          begin
            ItemPath := AppDir + '\' + FileName;
            if FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0 then
              DelTree(ItemPath, True, True, True)
            else
              DeleteFile(ItemPath);
          end;
        until not FindNext(FindRec);
      finally
        FindClose(FindRec);
      end;
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
  begin
    // 1. Apagar atalhos antigos do Menu Iniciar e Desktop
    DeleteOldShortcuts;
    // 2. Limpar os arquivos da versão anterior (exceto banco de dados)
    WipeAppDir;
  end;
end;

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
; Atualização automática (instalação silenciosa): reabre o app sozinho
Filename: "{app}\{#MyAppExeName}"; Flags: nowait; Check: WizardSilent
