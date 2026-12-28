; Havoc Windows installer (Inno Setup 6.3+ / 7).
;
; Build from the repository root:
;   ISCC.exe /DAppVersion=1.2.0 /DStageDir=C:\path\to\havoc installer\havoc.iss
; Output: dist\installer\Havoc-Setup-<version>.exe
;
; The installer:
;   - installs Havoc.exe, the 4 original default sound packs (32 owner-supplied original MP3s, included with permission), the
;     Vosk model, LICENSE, THIRD-PARTY.md and the licenses/ texts into
;     C:\Program Files\Havoc;
;   - never overwrites existing pack files or the speech model on an update
;     (onlyifdoesntexist), so the user's settings.json, hotkeys, volume trim,
;     cooldowns and enabled flags in pack.json stay intact;
;   - gives users write access to that folder so Havoc keeps settings, packs and
;     logs in C:\Program Files\Havoc instead of falling back to %APPDATA%;
;   - detects VB-Cable; when missing, asks the user and downloads the official,
;     unmodified VB-Cable package from vb-audio.com (SHA-256 checked), extracts it
;     and runs VB-Audio's own VBCABLE_Setup_x64.exe silently (-i -h). VB-Cable is
;     NOT bundled: it is donationware by VB-Audio Software (origin www.vb-cable.com)
;     and the user gets the donation/license notice before and after setup. See
;     THIRD-PARTY.md for the VB-Audio terms;
;   - asks for a restart when VB-Cable was installed (the driver needs it);
;   - creates a Start Menu shortcut and an optional desktop icon;
;   - can start Havoc when setup finishes;
;   - ships 39 installer languages with automatic Windows language selection
;     (Hindi uses the English wizard with Hindi options).

#ifndef AppVersion
  #define AppVersion "1.2.0"
#endif
#ifndef StageDir
  #define StageDir ".."
#endif

#define VBCableUrl "https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack46.zip"
#define VBCableFile "VBCABLE_Driver_Pack46.zip"
#define VBCableSha256 "bc44e8974191a5a2427d6c979e2dab08dbb09925f3f435dfa2f0ba3e45b6eb90"

[Setup]
AppId={{8E3B6C1D-2A47-4F0D-9B1E-6C5A7D3F2E10}
AppName=Havoc
AppVersion={#AppVersion}
AppVerName=Havoc {#AppVersion}
AppPublisher=Havoc
AppPublisherURL=https://github.com/Sylq1/havoc
AppSupportURL=https://github.com/Sylq1/havoc/issues
AppUpdatesURL=https://github.com/Sylq1/havoc/releases
DefaultDirName={autopf}\Havoc
DefaultGroupName=Havoc
DisableProgramGroupPage=yes
OutputDir={#StageDir}\dist\installer
OutputBaseFilename=Havoc-Setup-{#AppVersion}
SetupIconFile={#StageDir}\assets\havoc.ico
UninstallDisplayIcon={app}\Havoc.exe
UninstallDisplayName=Havoc
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
PrivilegesRequired=admin
WizardStyle=modern dynamic
ShowLanguageDialog=auto
CloseApplications=yes
RestartIfNeededByRun=no
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName=Havoc
VersionInfoDescription=Havoc installer

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "nl"; MessagesFile: "Languages\nl.isl"
Name: "fr"; MessagesFile: "Languages\fr.isl"
Name: "de"; MessagesFile: "Languages\de.isl"
Name: "es"; MessagesFile: "Languages\es.isl"
Name: "it"; MessagesFile: "Languages\it.isl"
Name: "pt"; MessagesFile: "Languages\pt.isl"
Name: "pt_br"; MessagesFile: "Languages\pt_br.isl"
Name: "pl"; MessagesFile: "Languages\pl.isl"
Name: "cs"; MessagesFile: "Languages\cs.isl"
Name: "sk"; MessagesFile: "Languages\sk.isl"
Name: "hu"; MessagesFile: "Languages\hu.isl"
Name: "ro"; MessagesFile: "Languages\ro.isl"
Name: "bg"; MessagesFile: "Languages\bg.isl"
Name: "el"; MessagesFile: "Languages\el.isl"
Name: "hr"; MessagesFile: "Languages\hr.isl"
Name: "sr"; MessagesFile: "Languages\sr.isl"
Name: "sl"; MessagesFile: "Languages\sl.isl"
Name: "sv"; MessagesFile: "Languages\sv.isl"
Name: "da"; MessagesFile: "Languages\da.isl"
Name: "no"; MessagesFile: "Languages\no.isl"
Name: "fi"; MessagesFile: "Languages\fi.isl"
Name: "et"; MessagesFile: "Languages\et.isl"
Name: "lv"; MessagesFile: "Languages\lv.isl"
Name: "lt"; MessagesFile: "Languages\lt.isl"
Name: "uk"; MessagesFile: "Languages\uk.isl"
Name: "ru"; MessagesFile: "Languages\ru.isl"
Name: "tr"; MessagesFile: "Languages\tr.isl"
Name: "ar"; MessagesFile: "Languages\ar.isl"
Name: "he"; MessagesFile: "Languages\he.isl"
Name: "hi"; MessagesFile: "compiler:Default.isl,Languages\Hindi.isl"
Name: "id"; MessagesFile: "Languages\id.isl"
Name: "ms"; MessagesFile: "Languages\ms.isl"
Name: "th"; MessagesFile: "Languages\th.isl"
Name: "vi"; MessagesFile: "Languages\vi.isl"
Name: "ja"; MessagesFile: "Languages\ja.isl"
Name: "ko"; MessagesFile: "Languages\ko.isl"
Name: "zh_hans"; MessagesFile: "Languages\zh_hans.isl"
Name: "zh_hant"; MessagesFile: "Languages\zh_hant.isl"

[CustomMessages]
UninstallShortcut=Uninstall Havoc
TaskVBCable=Install VB-Cable virtual audio cable if it is missing (free donationware from VB-Audio, origin www.vb-cable.com; downloads from vb-audio.com)
TaskAudioDevice=Audio device:
StatusWritePermissions=Setting write permissions for the Havoc data folder...
nl.UninstallShortcut=Havoc verwijderen
nl.TaskVBCable=Installeer de virtuele audiokabel VB-Cable als deze ontbreekt (gratis donatiesoftware van VB-Audio, www.vb-cable.com; downloads van vb-audio.com)
nl.TaskAudioDevice=Audioapparaat:
nl.StatusWritePermissions=Schrijfrechten instellen voor de gegevensmap Havoc...
fr.UninstallShortcut=Désinstaller Havoc
fr.TaskVBCable=Installez le câble audio virtuel VB-Cable s'il est manquant (logiciel gratuit financé par des dons de VB-Audio, origine www.vb-cable.com ; téléchargements depuis vb-audio.com)
fr.TaskAudioDevice=Dispositif audio :
fr.StatusWritePermissions=Définition des autorisations d'écriture pour le dossier de données Havoc...
de.UninstallShortcut=Havoc deinstallieren
de.TaskVBCable=Installieren Sie das virtuelle Audiokabel VB-Cable, falls es fehlt (kostenlose Spendenware von VB-Audio, www.vb-cable.com; Downloads von vb-audio.com).
de.TaskAudioDevice=Audiogerät:
de.StatusWritePermissions=Schreibberechtigungen für den Datenordner Havoc festlegen...
es.UninstallShortcut=Desinstalar Havoc
es.TaskVBCable=Instala el cable de audio virtual VB-Cable si no está instalado (software gratuito de donación de VB-Audio, origen www.vb-cable.com; descargas de vb-audio.com).
es.TaskAudioDevice=Dispositivo de audio:
es.StatusWritePermissions=Configurar permisos de escritura para la carpeta de datos Havoc...
it.UninstallShortcut=Disinstalla Havoc
it.TaskVBCable=Installa il cavo audio virtuale VB-Cable se manca (software gratuito con donazioni di VB-Audio, origine www.vb-cable.com; download da vb-audio.com)
it.TaskAudioDevice=Dispositivo audio:
it.StatusWritePermissions=Impostazione dei permessi di scrittura per la cartella dati Havoc...
pt.UninstallShortcut=Desinstalar Havoc
pt.TaskVBCable=Instale o VB-Cable Virtual Audio Cable se estiver em falta (software gratuito de donativos da VB-Audio, origem www.vb-cable.com; downloads em vb-audio.com)
pt.TaskAudioDevice=Dispositivo de áudio:
pt.StatusWritePermissions=Definir permissões de escrita para a pasta de dados Havoc...
pt_br.UninstallShortcut=Desinstalar Havoc
pt_br.TaskVBCable=Instale o VB-Cable Virtual Audio Cable se ele estiver faltando (software gratuito de doações da VB-Audio, origem www.vb-cable.com; downloads em vb-audio.com)
pt_br.TaskAudioDevice=Dispositivo de áudio:
pt_br.StatusWritePermissions=Definindo permissões de escrita para a pasta de dados Havoc...
pl.UninstallShortcut=Odinstaluj Havoc
pl.TaskVBCable=Zainstaluj wirtualny kabel audio VB-Cable, jeśli go brakuje (darmowe oprogramowanie od VB-Audio, źródło www.vb-cable.com; pliki do pobrania z vb-audio.com)
pl.TaskAudioDevice=Urządzenie audio:
pl.StatusWritePermissions=Ustawianie uprawnień zapisu dla folderu danych Havoc...
cs.UninstallShortcut=Odinstalovat Havoc
cs.TaskVBCable=Nainstalujte virtuální audio kabel VB-Cable, pokud chybí (bezplatný donationware z VB-Audio, origin www.vb-cable.com; ke stažení z vb-audio.com)
cs.TaskAudioDevice=Zvukové zařízení:
cs.StatusWritePermissions=Nastavení oprávnění k zápisu pro datovou složku Havoc...
sk.UninstallShortcut=Odinštalovať Havoc
sk.TaskVBCable=Nainštalujte virtuálny audio kábel VB-Cable, ak chýba (bezplatný darovací softvér z VB-Audio, pôvod www.vb-cable.com; sťahovanie z vb-audio.com)
sk.TaskAudioDevice=Zvukové zariadenie:
sk.StatusWritePermissions=Nastavenie oprávnení na zápis pre dátový priečinok Havoc...
hu.UninstallShortcut=Eltávolítás Havoc
hu.TaskVBCable=Telepítsd a VB-Cable virtuális audiokábelt, ha hiányzik (ingyenes adományozási szoftver innen: VB-Audio, eredeti: www.vb-cable.com; letöltések innen: vb-audio.com)
hu.TaskAudioDevice=Hangeszköz:
hu.StatusWritePermissions=Írási jogosultságok beállítása a Havoc adatmappához...
ro.UninstallShortcut=Dezinstalare Havoc
ro.TaskVBCable=Instalați cablul audio virtual VB-Cable dacă lipsește (software gratuit de la VB-Audio, original www.vb-cable.com; descărcări de la vb-audio.com)
ro.TaskAudioDevice=Dispozitiv audio:
ro.StatusWritePermissions=Se setează permisiunile de scriere pentru folderul de date Havoc...
bg.UninstallShortcut=Деинсталиране Havoc
bg.TaskVBCable=Инсталирайте VB-Cable виртуален аудио кабел, ако липсва (безплатен софтуер за дарения от VB-Audio, origin www.vb-cable.com; изтегляния от vb-audio.com)
bg.TaskAudioDevice=Аудио устройство:
bg.StatusWritePermissions=Задаване на права за запис за папката с данни Havoc...
el.UninstallShortcut=Απεγκατάσταση Havoc
el.TaskVBCable=Εγκαταστήστε το εικονικό καλώδιο ήχου VB-Cable εάν λείπει (δωρεάν donationware από VB-Audio, origin www.vb-cable.com· λήψεις από vb-audio.com)
el.TaskAudioDevice=Συσκευή ήχου:
el.StatusWritePermissions=Ορισμός δικαιωμάτων εγγραφής για τον φάκελο δεδομένων Havoc...
hr.UninstallShortcut=Deinstaliraj Havoc
hr.TaskVBCable=Instalirajte VB-Cable virtualni audio kabel ako nedostaje (besplatni donationware od VB-Audio, izvor www.vb-cable.com; preuzimanja od vb-audio.com)
hr.TaskAudioDevice=Audio uređaj:
hr.StatusWritePermissions=Postavljanje dozvola za pisanje za mapu podataka Havoc...
sr.UninstallShortcut=Деинсталирај Havoc
sr.TaskVBCable=Инсталирајте VB-Cable виртуелни аудио кабл ако недостаје (бесплатни донацијски софтвер са VB-Audio, порекло www.vb-cable.com; преузимања са vb-audio.com)
sr.TaskAudioDevice=Аудио уређај:
sr.StatusWritePermissions=Подешавање дозвола за писање за фасциклу података Havoc...
sl.UninstallShortcut=Odstrani Havoc
sl.TaskVBCable=Namestite virtualni avdio kabel VB-Cable, če manjka (brezplačna programska oprema za donacije iz VB-Audio, izvor www.vb-cable.com; prenosi iz vb-audio.com)
sl.TaskAudioDevice=Zvočna naprava:
sl.StatusWritePermissions=Nastavljanje dovoljenj za pisanje za podatkovno mapo Havoc ...
sv.UninstallShortcut=Avinstallera Havoc
sv.TaskVBCable=Installera VB-Cable virtuell ljudkabel om den saknas (gratis donationsprogramvara från VB-Audio, ursprung www.vb-cable.com; nedladdningar från vb-audio.com)
sv.TaskAudioDevice=Ljudenhet:
sv.StatusWritePermissions=Ställer in skrivbehörigheter för datamappen Havoc...
da.UninstallShortcut=Afinstaller Havoc
da.TaskVBCable=Installer VB-Cable virtuelt lydkabel, hvis det mangler (gratis donationssoftware fra VB-Audio, oprindelse www.vb-cable.com; downloads fra vb-audio.com)
da.TaskAudioDevice=Lydenhed:
da.StatusWritePermissions=Indstiller skrivetilladelser for datamappen Havoc...
no.UninstallShortcut=Avinstaller Havoc
no.TaskVBCable=Installer VB-Cable virtuell lydkabel hvis den mangler (gratis donasjonsprogramvare fra VB-Audio, opprinnelse www.vb-cable.com; nedlastinger fra vb-audio.com)
no.TaskAudioDevice=Lydenhet:
no.StatusWritePermissions=Angir skriverettigheter for datamappen Havoc...
fi.UninstallShortcut=Poista asennus Havoc
fi.TaskVBCable=Asenna VB-Cable virtuaalinen äänikaapeli, jos se puuttuu (ilmainen lahjoitusohjelmisto osoitteesta VB-Audio, alkuperäinen www.vb-cable.com; lataukset osoitteesta vb-audio.com)
fi.TaskAudioDevice=Äänilaite:
fi.StatusWritePermissions=Kirjoitusoikeuksien määrittäminen Havoc-datakansiolle...
et.UninstallShortcut=Desinstalli Havoc
et.TaskVBCable=Paigalda VB-Cable virtuaalne audiokaabel, kui see puudub (tasuta annetustarkvara saidilt VB-Audio, originaal www.vb-cable.com; allalaadimised saidilt vb-audio.com)
et.TaskAudioDevice=Heliseade:
et.StatusWritePermissions=Havoc andmekausta kirjutamisõiguste määramine...
lv.UninstallShortcut=Atinstalēt Havoc
lv.TaskVBCable=Instalējiet VB-Cable virtuālo audio kabeli, ja tā trūkst (bezmaksas ziedojumu programmatūra no VB-Audio, oriģināls www.vb-cable.com; lejupielādes no vb-audio.com)
lv.TaskAudioDevice=Audioierīce:
lv.StatusWritePermissions=Notiek rakstīšanas atļauju iestatīšana datu mapei Havoc...
lt.UninstallShortcut=Pašalinti Havoc
lt.TaskVBCable=Įdiekite VB-Cable virtualų garso kabelį, jei jo nėra (nemokama dovanojimo programinė įranga iš VB-Audio, original www.vb-cable.com; atsisiuntimai iš vb-audio.com)
lt.TaskAudioDevice=Garso įrenginys:
lt.StatusWritePermissions=Nustatomi rašymo leidimai aplankui Havoc duomenų...
uk.UninstallShortcut=Видалити Havoc
uk.TaskVBCable=Встановіть віртуальний аудіокабель VB-Cable, якщо він відсутній (безкоштовне програмне забезпечення для донацій від VB-Audio, origin www.vb-cable.com; завантаження з vb-audio.com)
uk.TaskAudioDevice=Аудіопристрій:
uk.StatusWritePermissions=Налаштування прав запису для папки даних Havoc...
ru.UninstallShortcut=Удалить Havoc
ru.TaskVBCable=Установите виртуальный аудиокабель VB-Cable, если он отсутствует (бесплатное ПО, распространяемое за счёт пожертвований, от VB-Audio, источник www.vb-cable.com; скачать можно с vb-audio.com).
ru.TaskAudioDevice=Аудиоустройство:
ru.StatusWritePermissions=Настройка прав доступа на запись для папки данных Havoc...
tr.UninstallShortcut=Kaldır Havoc
tr.TaskVBCable=Eksikse VB-Cable sanal ses kablosunu yükleyin (VB-Audio adresinden ücretsiz bağış yazılımı, kaynak www.vb-cable.com; indirmeler vb-audio.com adresinden yapılabilir)
tr.TaskAudioDevice=Ses cihazı:
tr.StatusWritePermissions=Havoc veri klasörü için yazma izinleri ayarlanıyor...
ar.UninstallShortcut=إلغاء تثبيت Havoc
ar.TaskVBCable=قم بتثبيت كبل الصوت الظاهري VB-Cable إذا كان مفقودًا (برنامج مجاني للتبرع من VB-Audio، المصدر www.vb-cable.com؛ التنزيلات من vb-audio.com)
ar.TaskAudioDevice=جهاز صوتي:
ar.StatusWritePermissions=ضبط أذونات الكتابة لمجلد البيانات Havoc...
he.UninstallShortcut=הסרת Havoc
he.TaskVBCable=התקן כבל שמע וירטואלי VB-Cable אם הוא חסר (תוכנה חינמית לתרומות מ- VB-Audio, מקור www.vb-cable.com; הורדות מ- vb-audio.com)
he.TaskAudioDevice=התקן שמע:
he.StatusWritePermissions=הגדרת הרשאות כתיבה עבור תיקיית הנתונים Havoc...
hi.UninstallShortcut=अनइंस्टॉल करें Havoc
hi.TaskVBCable=यदि वर्चुअल ऑडियो केबल VB-Cable मौजूद नहीं है, तो उसे इंस्टॉल करें (यह VB-Audio से मुफ्त डोनेशनवेयर है, ओरिजिन www.vb-cable.com से है; डाउनलोड vb-audio.com से उपलब्ध हैं)।
hi.TaskAudioDevice=ऑडियो डिवाइस:
hi.StatusWritePermissions=Havoc डेटा फ़ोल्डर के लिए लेखन अनुमतियाँ सेट की जा रही हैं...
id.UninstallShortcut=Hapus instalasi Havoc
id.TaskVBCable=Instal kabel audio virtual VB-Cable jika belum terpasang (perangkat lunak donasi gratis dari VB-Audio, asal www.vb-cable.com; unduhan dari vb-audio.com)
id.TaskAudioDevice=Perangkat audio:
id.StatusWritePermissions=Mengatur izin tulis untuk folder data Havoc...
ms.UninstallShortcut=Nyahpasang Havoc
ms.TaskVBCable=Pasang kabel audio maya VB-Cable jika ia hilang (perisian derma percuma daripada VB-Audio, asal www.vb-cable.com; muat turun daripada vb-audio.com)
ms.TaskAudioDevice=Peranti audio:
ms.StatusWritePermissions=Menetapkan kebenaran tulis untuk folder data Havoc...
th.UninstallShortcut=ถอนการติดตั้ง Havoc
th.TaskVBCable=ติดตั้ง VB-Cable virtual audio cable หากไม่มี (ซอฟต์แวร์บริจาคฟรีจาก VB-Audio, origin www.vb-cable.com; ดาวน์โหลดจาก vb-audio.com)
th.TaskAudioDevice=อุปกรณ์เสียง:
th.StatusWritePermissions=กำลังตั้งค่าสิทธิ์การเขียนสำหรับโฟลเดอร์ข้อมูล Havoc...
vi.UninstallShortcut=Gỡ cài đặt Havoc
vi.TaskVBCable=Cài đặt cáp âm thanh ảo VB-Cable nếu chưa có (phần mềm miễn phí từ VB-Audio, nguồn gốc www.vb-cable.com; tải xuống từ vb-audio.com)
vi.TaskAudioDevice=Thiết bị âm thanh:
vi.StatusWritePermissions=Thiết lập quyền ghi cho thư mục dữ liệu Havoc...
ja.UninstallShortcut=アンインストール Havoc
ja.TaskVBCable=VB-Cable仮想オーディオケーブルがインストールされていない場合はインストールしてください（VB-Audioからの無料寄付ウェア、www.vb-cable.comから入手、vb-audio.comからダウンロード可能）。
ja.TaskAudioDevice=オーディオ機器:
ja.StatusWritePermissions=Havocデータフォルダの書き込み権限を設定しています...
ko.UninstallShortcut=Havoc 제거
ko.TaskVBCable=가상 오디오 케이블이 설치되어 있지 않으면 VB-Cable을 설치하세요(VB-Audio에서 무료로 제공되는 기부형 소프트웨어, 출처 www.vb-cable.com, vb-audio.com에서 다운로드 가능).
ko.TaskAudioDevice=오디오 장치:
ko.StatusWritePermissions=Havoc 데이터 폴더에 대한 쓰기 권한을 설정하는 중...
zh_hans.UninstallShortcut=卸载 Havoc
zh_hans.TaskVBCable=如果缺少 VB-Cable 虚拟音频线，请安装（免费捐赠软件，来自 VB-Audio，来源 www.vb-cable.com；可从 vb-audio.com 下载）
zh_hans.TaskAudioDevice=音频设备：
zh_hans.StatusWritePermissions=正在设置 Havoc 数据文件夹的写入权限...
zh_hant.UninstallShortcut=卸載 Havoc
zh_hant.TaskVBCable=如果缺少 VB-Cable 虛擬音訊纜線，請安裝（免費捐贈軟體，來自 VB-Audio，來源 www.vb-cable.com；可從 vb-audio.com 下載）
zh_hant.TaskAudioDevice=音訊裝置：
zh_hant.StatusWritePermissions=正在設定 Havoc 資料夾的寫入權限...

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "vbcable"; Description: "{cm:TaskVBCable}"; GroupDescription: "{cm:TaskAudioDevice}"

[Files]
Source: "{#StageDir}\dist\Havoc.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\data\packs\*"; DestDir: "{app}\packs"; Flags: onlyifdoesntexist recursesubdirs createallsubdirs
Source: "{#StageDir}\data\models\vosk-model-small-en-us-0.15\*"; DestDir: "{app}\models\vosk-model-small-en-us-0.15"; Flags: onlyifdoesntexist recursesubdirs createallsubdirs
Source: "{#StageDir}\assets\havoc.ico"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "{#StageDir}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\THIRD-PARTY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{group}\Havoc"; Filename: "{app}\Havoc.exe"
Name: "{group}\{cm:UninstallShortcut}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Havoc"; Filename: "{app}\Havoc.exe"; Tasks: desktopicon

[Run]
Filename: "{sys}\icacls.exe"; Parameters: """{app}"" /grant *S-1-5-32-545:(OI)(CI)M /T /Q"; StatusMsg: "{cm:StatusWritePermissions}"; Flags: runhidden waituntilterminated
Filename: "{app}\Havoc.exe"; Description: "{cm:LaunchProgram,Havoc}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallDelete]
Type: filesandordirs; Name: "{app}\logs"
Type: filesandordirs; Name: "{app}\cache"

[Code]
var
  VBCableInstallFailed: Boolean;
  VBCableNeedsRestart: Boolean;

function VBCableIsDetected(): Boolean;
begin
  Result :=
    RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\VB-Cable') or
    RegKeyExists(HKLM, 'SOFTWARE\VB-Audio\Cable') or
    DirExists(ExpandConstant('{commonpf}\VB\CABLE')) or
    DirExists(ExpandConstant('{commonpf32}\VB\CABLE'));
end;

procedure InstallVBCable();
var
  ZipPath, DestDir, SetupExe, PsCommand: String;
  ResultCode: Integer;
begin
  { VB-Audio's licensing page requires the origin and the donationware notice to be
    shown when VB-CABLE is distributed with / installed by another product. }
  if SuppressibleMsgBox(
    'Havoc can install VB-Cable for you.' + #13#10#13#10 +
    'VB-Cable is a free donationware virtual audio cable from VB-Audio Software (origin: www.vb-cable.com). ' +
    'Havoc downloads the official, unmodified package from vb-audio.com and starts VB-Audio''s own setup silently. ' +
    'VB-CABLE is a donationware, all participations are welcome: if you find it useful, please donate or buy a license at ' +
    'https://vb-audio.com/Cable/ (professional use requires a VB-Audio license).' + #13#10#13#10 +
    'Install VB-Cable now?', mbConfirmation, MB_YESNO, IDYES) <> IDYES then
  begin
    Log('VB-Cable: skipped by the user.');
    exit;
  end;

  DestDir := ExpandConstant('{tmp}\vbcable');
  ForceDirectories(DestDir);
  ZipPath := ExpandConstant('{tmp}\{#VBCableFile}');

  Log('VB-Cable: not installed. Downloading {#VBCableUrl}');
  try
    DownloadTemporaryFile('{#VBCableUrl}', '{#VBCableFile}', '{#VBCableSha256}', nil);
    Log('VB-Cable: download verified (SHA-256 matches).');
  except
    VBCableInstallFailed := True;
    Log('VB-Cable: download failed: ' + GetExceptionMessage);
    SuppressibleMsgBox('Havoc is installed, but VB-Cable could not be downloaded automatically.' + #13#10 +
      'Install VB-Cable manually from https://vb-audio.com/Cable/ and restart Windows.' + #13#10#13#10 +
      'Details: ' + GetExceptionMessage, mbError, MB_OK, IDOK);
    exit;
  end;

  Log('VB-Cable: extracting to ' + DestDir);
  if (not Exec(ExpandConstant('{sys}\tar.exe'), '-xf "' + ZipPath + '" -C "' + DestDir + '"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode)) or (ResultCode <> 0) then
  begin
    Log('VB-Cable: tar.exe failed (code ' + IntToStr(ResultCode) + '), trying PowerShell Expand-Archive.');
    PsCommand := '-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath ''' + ZipPath + ''' -DestinationPath ''' + DestDir + ''' -Force"';
    if (not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), PsCommand, '', SW_HIDE, ewWaitUntilTerminated, ResultCode)) or (ResultCode <> 0) then
    begin
      VBCableInstallFailed := True;
      Log('VB-Cable: extracting failed (code ' + IntToStr(ResultCode) + ').');
      SuppressibleMsgBox('Havoc is installed, but VB-Cable could not be unpacked automatically.' + #13#10 +
        'Install VB-Cable manually from https://vb-audio.com/Cable/ and restart Windows.', mbError, MB_OK, IDOK);
      exit;
    end;
  end;

  SetupExe := DestDir + '\VBCABLE_Setup_x64.exe';
  if not FileExists(SetupExe) then
  begin
    VBCableInstallFailed := True;
    Log('VB-Cable: VBCABLE_Setup_x64.exe is missing after extraction.');
    SuppressibleMsgBox('Havoc is installed, but the VB-Cable setup program was not found after unpacking.' + #13#10 +
      'Install VB-Cable manually from https://vb-audio.com/Cable/ and restart Windows.', mbError, MB_OK, IDOK);
    exit;
  end;

  Log('VB-Cable: running VBCABLE_Setup_x64.exe -i -h');
  if not Exec(SetupExe, '-i -h', DestDir, SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    VBCableInstallFailed := True;
    Log('VB-Cable: could not start the VB-Cable setup program.');
    SuppressibleMsgBox('Havoc is installed, but the VB-Cable setup could not be started.' + #13#10 +
      'Install VB-Cable manually from https://vb-audio.com/Cable/ and restart Windows.', mbError, MB_OK, IDOK);
    exit;
  end;

  Log('VB-Cable: setup finished with exit code ' + IntToStr(ResultCode));
  if (ResultCode <> 0) and (ResultCode <> 3010) and (ResultCode <> 1641) then
  begin
    VBCableInstallFailed := True;
    SuppressibleMsgBox('Havoc is installed, but the VB-Cable setup returned error code ' + IntToStr(ResultCode) + '.' + #13#10 +
      'Install VB-Cable manually from https://vb-audio.com/Cable/ and restart Windows.', mbError, MB_OK, IDOK);
    exit;
  end;

  if VBCableIsDetected() then
    Log('VB-Cable: installed and detected.')
  else
    Log('VB-Cable: setup finished; the driver is detected after the Windows restart.');
  VBCableNeedsRestart := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if VBCableIsDetected() then
      Log('VB-Cable: already installed; nothing to do.')
    else if not WizardIsTaskSelected('vbcable') then
      Log('VB-Cable: not installed; automatic installation skipped by task selection.')
    else
      InstallVBCable();
  end;
end;

function NeedRestart(): Boolean;
begin
  Result := VBCableNeedsRestart;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpFinished then
  begin
    if VBCableInstallFailed then
      WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 +
        'VB-Cable was not installed automatically. Install it from https://vb-audio.com/Cable/ and restart Windows.'
    else if VBCableNeedsRestart then
      WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 +
        'VB-Cable was installed. If "CABLE Input" does not show up in Havoc yet, restart Windows once.' + #13#10 +
        'VB-Cable is donationware from VB-Audio (www.vb-cable.com): if it helps you, support the author at https://vb-audio.com/Cable/.';
  end;
end;
