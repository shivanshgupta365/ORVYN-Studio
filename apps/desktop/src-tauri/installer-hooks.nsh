!macro NSIS_HOOK_PREINSTALL
  IfFileExists "$EXEDIR\engine\python\python.exe" runtime_present
    IfSilent runtime_missing_silent
    MessageBox MB_OK|MB_ICONSTOP "Keep this installer beside the complete engine folder from the ORVYN offline kit."
    runtime_missing_silent:
    SetErrorLevel 2
    Abort
  runtime_present:
!macroend

!macro NSIS_HOOK_POSTINSTALL
  DetailPrint "Installing ORVYN's local models and managed Python runtimes..."
  nsExec::ExecToLog '"$EXEDIR\engine\python\python.exe" "$EXEDIR\engine\scripts\bootstrap_runtime.py" --app-dir "$INSTDIR"'
  Pop $0
  StrCmp $0 "0" runtime_ready
    IfSilent runtime_failed_silent
    MessageBox MB_OK|MB_ICONSTOP "The local engine installation did not finish. Keep the offline kit intact and run the installer again."
    runtime_failed_silent:
    SetErrorLevel 3
    Abort
  runtime_ready:
!macroend
