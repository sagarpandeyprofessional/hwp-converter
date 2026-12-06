-- Drop .hwp / .hwpx files on this app to get A4 PDFs saved beside them.

on open droppedItems
	set args to ""
	repeat with anItem in droppedItems
		set args to args & " " & quoted form of POSIX path of anItem
	end repeat
	set firstFolder to do shell script "dirname " & quoted form of POSIX path of (item 1 of droppedItems)
	-- The exit code is appended so the full report survives (AppleScript keeps only stderr on failure).
	set raw to do shell script "$HOME/.local/bin/hwp2pdf" & args & " 2>&1; echo \"EXIT:$?\""
	set exitCode to last paragraph of raw
	set report to text 1 thru -((length of exitCode) + 2) of raw
	if exitCode is "EXIT:0" then
		set outcome to "done"
	else
		set outcome to "some files failed"
	end if
	set choice to button returned of (display dialog report with title "HWP to PDF: " & outcome buttons {"Show PDFs", "OK"} default button "OK")
	if choice is "Show PDFs" then do shell script "open " & quoted form of firstFolder
end open

on run
	display dialog "Drag .hwp or .hwpx files onto this app icon. The PDFs are saved next to the originals." with title "HWP to PDF" buttons {"OK"} default button "OK"
end run
