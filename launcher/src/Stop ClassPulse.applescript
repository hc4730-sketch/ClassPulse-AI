-- Stop ClassPulse.app: stop the ClassPulse service that ClassPulse.app started (nothing else).
-- Built by launcher/build_launcher.sh, which fills in the project folder below.
property projectRoot : "__PROJECT_ROOT__"

on run
	set launcherScript to projectRoot & "/launcher/classpulse_launcher.sh"
	try
		set msg to do shell script quoted form of launcherScript & " stop"
		display dialog msg buttons {"OK"} default button "OK" with title "Stop ClassPulse" giving up after 30
	on error errMsg
		display dialog "ClassPulse could not be stopped." & return & return & errMsg buttons {"OK"} default button "OK" with title "Stop ClassPulse" with icon stop giving up after 300
	end try
end run
