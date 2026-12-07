-- ClassPulse.app: start ClassPulse (or open the one already running) in the browser.
-- Built by launcher/build_launcher.sh, which fills in the project folder below.
property projectRoot : "__PROJECT_ROOT__"

on run
	set launcherScript to projectRoot & "/launcher/classpulse_launcher.sh"
	set logFolder to projectRoot & "/launcher/logs"
	try
		do shell script "test -x " & quoted form of launcherScript
	on error
		display dialog "The ClassPulse launcher script was not found:" & return & launcherScript & return & return & "If the project folder was moved, run launcher/build_launcher.sh again." buttons {"OK"} default button "OK" with title "ClassPulse" with icon stop
		return
	end try
	display notification "Opening ClassPulse. The browser opens when it is ready." with title "ClassPulse"
	try
		do shell script quoted form of launcherScript & " open"
	on error errMsg
		set choice to button returned of (display dialog "ClassPulse could not start." & return & return & errMsg & return & return & "Logs: " & logFolder buttons {"Open logs folder", "OK"} default button "OK" with title "ClassPulse" with icon stop giving up after 300)
		if choice is "Open logs folder" then do shell script "open " & quoted form of logFolder
	end try
end run
