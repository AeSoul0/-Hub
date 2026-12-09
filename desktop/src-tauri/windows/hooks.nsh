; @file desktop/src-tauri/windows/hooks.nsh
; @description The name Windows shows is ÆHub (Tauri NSIS installer hooks).
;
; productName stays "AEHub": it names the installer file (GitHub renames
; release assets with characters such as Æ, which would break latest.json),
; the install folder and the registry keys an update looks for. What the
; owner sees is renamed here, after Tauri's installer has made it:
; - the Start menu and desktop shortcuts become ÆHub.lnk;
; - Settings → Apps lists ÆHub.
; The desktop shortcut ticked on the finish page is made after these hooks:
; the app renames it at its first start (main.rs, show_the_ae_name).
; makensis reads this file as UTF-8 (-INPUTCHARSET UTF8).

!define AEHUB_SHOWN_NAME "ÆHub"

!macro AEHUB_RENAME_SHORTCUT FOLDER
  ${If} ${FileExists} "${FOLDER}\${PRODUCTNAME}.lnk"
    ${If} ${FileExists} "${FOLDER}\${AEHUB_SHOWN_NAME}.lnk"
      Delete "${FOLDER}\${PRODUCTNAME}.lnk"
    ${Else}
      Rename "${FOLDER}\${PRODUCTNAME}.lnk" "${FOLDER}\${AEHUB_SHOWN_NAME}.lnk"
    ${EndIf}
  ${EndIf}
!macroend

!macro NSIS_HOOK_POSTINSTALL
  !insertmacro AEHUB_RENAME_SHORTCUT "$SMPROGRAMS"
  !insertmacro AEHUB_RENAME_SHORTCUT "$SMPROGRAMS\$AppStartMenuFolder"
  !insertmacro AEHUB_RENAME_SHORTCUT "$DESKTOP"
  WriteRegStr SHCTX "${UNINSTKEY}" "DisplayName" "${AEHUB_SHOWN_NAME}"
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  ; An update keeps the shortcuts, as Tauri's uninstaller does.
  ${If} $UpdateMode <> 1
    Delete "$SMPROGRAMS\${AEHUB_SHOWN_NAME}.lnk"
    Delete "$SMPROGRAMS\$AppStartMenuFolder\${AEHUB_SHOWN_NAME}.lnk"
    Delete "$DESKTOP\${AEHUB_SHOWN_NAME}.lnk"
  ${EndIf}
!macroend
