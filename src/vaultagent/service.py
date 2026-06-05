"""Windows service wrapper for VaultAgent."""
try:
    import win32serviceutil  # type: ignore[import-untyped]
    import win32service  # type: ignore[import-untyped]
    import win32event  # type: ignore[import-untyped]
    import servicemanager  # type: ignore[import-untyped]
except ImportError:
    raise ImportError("pywin32 is required for Windows service support. "
                      "Install with: pip install vaultagent[win-service]")


class VaultAgentService(win32serviceutil.ServiceFramework):
    _svc_name_ = "VaultAgent"
    _svc_display_name_ = "VaultAgent Knowledge Base Agent"
    _svc_description_ = "Personal knowledge base agent for Obsidian Vault"

    def __init__(self, args):
        win32serviceutil.ServiceFramework.__init__(self, args)
        self._stop_event = win32event.CreateEvent(None, 0, 0, None)

    def SvcDoRun(self):
        servicemanager.LogMsg(
            servicemanager.EVENTLOG_INFORMATION_TYPE,
            servicemanager.PYS_SERVICE_STARTED,
            (self._svc_name_, ""),
        )
        from vaultagent.cli.server import run_server
        try:
            run_server()
        except Exception:
            pass

    def SvcStop(self):
        from vaultagent.cli.server import run_server
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self._stop_event)
        self.ReportServiceStatus(win32service.SERVICE_STOPPED)


def install_service():
    win32serviceutil.InstallService(
        None, "VaultAgent", "VaultAgent Knowledge Base Agent",
        startType="auto",
    )
    print("VaultAgent service installed (auto-start).")


def uninstall_service():
    win32serviceutil.RemoveService("VaultAgent")
    print("VaultAgent service uninstalled.")


if __name__ == "__main__":
    win32serviceutil.HandleCommandLine(VaultAgentService)
