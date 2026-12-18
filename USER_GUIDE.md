VOICE ASSISTANT - USER GUIDE
============================
Built for: Windows 10/11 64-bit PCs, tuned for CPU-only machines with a hard disk.

Everything runs OFFLINE on your PC. The only internet use is the one-time model download
during installation (and web searches you ask for).


1. INSTALL (once, about 10 minutes)
-----------------------------------
1. Install Python 3.11 (64-bit) from python.org. On the first screen TICK "Add python.exe to PATH".
2. Unzip this folder somewhere simple, e.g. C:\VoiceAssistant (not inside Program Files).
3. Double-click install.bat. It installs the libraries and downloads the speech model (~150 MB).
   A hard disk is slow, so be patient. Wait for "Done".
4. Windows Settings > Privacy & security > Microphone: allow desktop apps to use the microphone.

START: double-click run.bat. Wait for the status to say  Listening: say "jarvis".
(First start loads the model from the HDD: 20-60 seconds. Later starts are faster.)


2. HOW TO TALK TO IT
--------------------
Default mode = wake word. Say the wake word followed by the command:
    "Jarvis, open Chrome"        "Jarvis, volume up"        "Jarvis, search for biryani recipes"
Or say just "Jarvis", wait for the beep and "Yes?", then say the command.

Other modes (Settings tab > Listening mode):
  wake_word      Hears everything, acts only after the wake word. Best default.
  push_to_talk   Hold F9 (changeable), speak, release. Most accurate, zero false triggers.
  always         No wake word needed. Only use in a quiet room.

Pause / resume from anywhere: Ctrl+Alt+J (or the Pause/Resume button, or say "stop listening").
Risky commands (shutdown, restart, sleep, empty recycle bin) ask "Are you sure?" - answer "yes".


3. GETTING THE BEST ACCURACY
----------------------------
- Use a headset or desk mic 15-30 cm from your mouth. This matters more than anything else.
- Speak at normal speed, with a short pause before and after.
- Windows Sound settings > Input: set the mic level so the bar reaches about 60-80% when speaking.
- The assistant gives Whisper a vocabulary hint made from YOUR app names and commands, so add your
  apps in the Shortcuts tab to improve recognition of them.
- Model choice (Settings > Speech model):
      small.en - default (v2). Much better with accents and noise, about 2-4 s per command on your CPU.
      distil-small.en - near small.en accuracy but faster. Falls back to small.en if it cannot load.
      base.en  - faster (1-2 s) but mishears more. Use only if small.en feels too slow.
      tiny.en  - fastest, least accurate.
      small    - multilingual (set Language to hi for Hindi, te for Telugu, or empty for auto).
                 Commands are matched against your phrases, so add phrases in that language
                 in the Commands tab. Accuracy for Indian languages with the small model is limited.
  Changing the model needs internet once (to download it) and a restart.
- If it hears the wrong word often, add that wrong word to "Wake word alternatives" (Settings).
- If it triggers the wrong command, raise "Match strictness". If it ignores you, lower it (try 70).
- Windows' Start menu search is used as a fallback for apps not in your Shortcuts list.


4. BUILT-IN COMMANDS (all editable)
-----------------------------------
Apps & web     open/launch/start <app, folder or site>      close <app>
               search for <words>      search youtube for <words>      tell me about <topic>
               what's the weather
Volume/media   volume up / down, mute, set volume to 40, pause, play music, next song, previous song
Windows        show desktop, minimize window, maximize window, full screen, switch window,
               close window, task manager, take a screenshot (saved in Pictures\Screenshots)
Browsing/edit  new tab, close tab, refresh, go back, scroll down/up, copy, paste, cut, select all,
               undo, redo, save, click, double click, right click, press <key>
Typing         type <words>      start dictation ... stop dictation      take a note <words>
               (notes go to Documents\voice_notes.txt)
Info           what time is it, what is the date, system status
Power          lock the computer, sleep the computer*, shut down the computer*, restart the computer*,
               cancel shutdown, empty recycle bin*          (* asks for confirmation)
Assistant      stop listening, what can you do, exit assistant, hello

Tip: the Commands tab lists every command and its phrases. Type a sentence in
"Test what a sentence would trigger" to see what it matches.


5. CUSTOMIZING - THE EASY WAY (no coding)
-----------------------------------------
Everything below is active immediately after saving.

A) Add your own apps / folders / websites  -> "Shortcuts" tab
   One per line:  name = target        e.g.
       whatsapp = C:\Users\YOU\AppData\Local\WhatsApp\WhatsApp.exe
       college folder = D:\College
       my site = https://example.com
   Then say "Jarvis, open college folder".

B) Add / edit commands  -> "Commands" tab
   1. Click "+ New". Give it a name.
   2. Phrases: one per line. Several ways of saying the same thing is good.
      Use {word} for a variable part, ONE per phrase. Example:  "play {query} on spotify"
   3. Choose an Action type and fill the Value (the hint under the type explains it).
   4. Optional spoken reply, e.g. "Opening {query} for you".
   5. Tick "Ask 'are you sure?' first" for anything risky.
   6. Save this command.

C) Change behaviour and decisions  -> "Settings" tab
   wake word, mode, hotkeys, strictness, confirmations, what to do when it doesn't understand
   (say sorry, or search the web), voice speed, microphone, speech model, noise filter.


6. ACTION TYPES (for the Commands tab)
--------------------------------------
open_target   open an app/folder/site from Shortcuts. Empty value = what you said ({target}).
close_app     close a running app by name.
url           open a web address. {query} is replaced by your spoken words (URL-encoded).
run           run any command line, e.g.  notepad.exe C:\notes.txt   or   shutdown /h
hotkey        press keys, e.g.  ctrl+shift+n   win+d   alt+tab
press_key     press one key, e.g.  enter
type          type text. {text} = what you said.
speak         say something back.
wait          pause N seconds (inside macros).
sequence      macro: several steps, one per line as  type: value
system        built-in operations (volume_up, lock, screenshot, time, ... full list in the hint).

Examples
  Study mode (macro)
     Phrases:  study mode
     Type:     sequence
     Value:    open_target: chrome
               wait: 2
               url: https://www.youtube.com/results?search_query=lofi+study
               open_target: notepad
     Reply:    Study mode on. Good luck!

  Open my Gmail inbox
     Phrases:  check my mail / check email
     Type:     url      Value: https://mail.google.com

  Hibernate (with confirmation)
     Phrases:  hibernate the computer
     Type:     run      Value: shutdown /h       [x] Ask "are you sure?"

  Spotify search
     Phrases:  play {query} on spotify
     Type:     url      Value: https://open.spotify.com/search/{query}


7. CUSTOMIZING - ADVANCED (editing files)
-----------------------------------------
config.json    all settings, apps, folders, websites
commands.json  all commands (same fields as the Commands tab)
Close the assistant before editing by hand. Delete a file to restore its defaults is NOT supported:
keep a backup copy before experimenting.


8. TROUBLESHOOTING
------------------
Nothing happens when I speak
  - Is the status "Listening"? If it says Paused, press Ctrl+Alt+J.
  - Watch the Assistant tab: if "You: ..." lines appear, hearing works and the issue is wake word/command.
    If nothing appears, check the microphone choice in Settings and Windows mic permissions.
It heard me but says "didn't understand"
  - Test the sentence in the Commands tab test box. Add the phrase you actually use, or lower strictness.
It hears its own voice / TV / music
  - Use a headset, or switch to push_to_talk mode, or turn off "Speak replies aloud".
Slow answers
  - Use base.en (or tiny.en). Close heavy programs. The first command after start is the slowest.
Keyboard/mouse commands do nothing in some programs
  - Windows blocks input into programs running "as administrator". Run run.bat as administrator too.
"Global hotkey unavailable"
  - Run as administrator, or change the hotkey in Settings.
Crash on start
  - Open assistant.log in this folder.

Limitations: it cannot hear you while it is speaking (to avoid listening to itself);
mouse commands act at the current pointer position; volume set is approximate (steps of 2%).

Privacy: audio is processed on your PC and is never stored or sent anywhere.


9. WHAT CHANGED IN VERSION 2 (understanding + app launching)
------------------------------------------------------------
Understanding (NLP layer). After the speech model turns your voice into text, three steps decide what you meant:
  1. Phrase matching (as before).
  2. Intent + entity detection: it spots the verb (open/launch/pull up/close/quit...) and "snaps" the app name
     to the closest app by spelling AND pronunciation. "open up the google crome for me" still opens Chrome.
  3. Meaning matching (optional add-on, needs fastembed): "make it louder" works even though your command says "volume up".
App launching. The assistant now scans your Start menu and Store apps at startup, so you do NOT need to type
paths. Your own Shortcuts tab still wins when you want a specific program. If it cannot start something it now
says so and writes the reason in the log (before, it claimed success).
Diagnostics (Assistant tab):
  Microphone test        say a sentence: it shows exactly what was heard and the mic level.
  Rescan installed apps  after installing a new program.
  Teach                  after "I didn't understand", pick the command it should have triggered; the exact
                         sentence is saved as a new phrase, so it improves with use.
If Chrome still does not open: check it is installed (Start menu), then read the red ERROR line in the log.

10. VOICE -> n8n AUTOMATION
---------------------------
In n8n create a workflow that starts with a Webhook node (method POST, path e.g. voice). Copy the Production URL
(http://localhost:5678/webhook/voice) into Settings > n8n webhook URL, and activate the workflow.
  - Say "Jarvis, automate send my daily report": the text arrives in n8n as body.text.
  - Set "If I don't understand" = n8n to forward every unrecognised sentence to n8n.
  - To make n8n talk back, end the workflow with a Respond to Webhook node returning {"reply": "Report sent"}.
  - For fixed voice commands, add a Commands-tab entry with Action type n8n and the webhook URL as the value.
To keep RAM and disk use low on your HDD, run n8n with npm (not Docker) and set the environment variable
EXECUTIONS_DATA_SAVE_ON_SUCCESS=none.


11. SHOW NUMBERS / NAMES (like Mac Voice Control)
-------------------------------------------------
Say "Jarvis, show numbers" (or press Ctrl+Alt+N, or the Show numbers button). A small yellow number appears on every
button, link, tab, menu item and text box of the window you are using. Then just say the number:
    "12"      "click 12"      "double click 7"      "right click 3"      "hover 5"
While numbers are showing you do NOT need the wake word.  "Jarvis, show names" also prints each item's name, so
you can say "click Save".  "Hide numbers" / "cancel" removes them; they also disappear after 60 seconds.
Setting "After clicking a number, show new numbers again" lets you chain clicks through menus.
Notes: it reads Windows' accessibility information, so it works in most apps. For Chrome/Edge page content, the
first scan may show only the browser buttons; say "refresh numbers" once. Windows running "as administrator" need
the assistant to run as administrator too. Very busy screens show the first 150 items. Games and apps that draw their
own interface may expose nothing. Scanning takes 1-5 seconds on your PC.

12. LANGUAGE INTELLIGENCE (phonetics, phonology, morphology, syntax, semantics, pragmatics)
------------------------------------------------------------------------------------------
When a sentence is not an exact command, the assistant tries these steps in order (Settings > "Smart language
understanding"):
  0  Your pronunciation library   explicit "heard = meant" corrections you taught it (always applied first).
  1  Phonetics + phonology        compares by SOUND, not spelling. Swapped sounds that people confuse (b/p, d/t, g/k,
                                  v/w, s/z, vowels) cost less, and a consonant "skeleton" is compared, so
                                  "gromo", "crome", "krome" all point to "chrome", "scren shoot" -> "screenshot".
  2  Morphology                   word forms: opens/opened/opening -> open, increasing -> increase, tabs -> tab.
  3  Semantics                    synonyms grouped into concepts: raise/boost/louder -> UP, sound/audio -> VOLUME.
  4  Syntax                       order and structure: "turn the volume down a bit", "lower the sound", "volume, lower it"
                                  all become DOWN + VOLUME; amounts ("a bit" = small, "a lot" = big, "twenty") are picked
                                  out; negation is respected ("don't mute it" does nothing).
  5  Pragmatics                   context and intent: "it's too loud" -> volume down; "I can't hear" -> volume up;
                                  "again" / "a bit more" repeat the last command; "close it" = the app you just opened;
                                  two equally likely apps -> it asks "Did you mean A or B?" and remembers your answer;
                                  nothing matches -> "Did you mean 'tell me the time'?" and if you say yes it LEARNS the new
                                  phrase automatically.
Teach it your voice (Language library tab):
  - "Learn by speaking": type a word (e.g. chrome), press the button, say it 3 times. Every different way it is
    misheard is saved. Variants that are already command words are skipped to avoid mistakes.
  - Or type lines by hand:  gromo = chrome
  - Word groups, sentence patterns and indirect requests are editable too. Example: add the line
        wipe: clean, wash      (a word group)     and the pattern      CLEAN WINDOW -> Close window
Tips: keep library entries to words you never use for anything else, because every entry replaces that word everywhere.
Everything is stored in lexicon.json (backup this file together with commands.json and config.json).


13. DICTATION (speak and it types)
----------------------------------
"Jarvis, start dictation" (also "start dictating"). From then on, everything you say is typed into the active window,
with NO wake word, until you say "stop dictation". Click where you want the text first (Word, Notepad, email...).
Long sessions are fine: it types sentence by sentence, never stores your whole talk in memory, and a backup copy is
appended to Documents\voice_dictation.txt. Dictation waits for a longer pause (1 second, adjustable in Settings) so
sentences are not cut in the middle. Speak in natural sentences, pause between them.
Say these words while dictating:
    comma   full stop (or period)   question mark   exclamation mark   colon   semicolon
    new line   new paragraph   bullet point   open bracket / close bracket   dash
    scratch that      removes the last sentence it typed
    correct X to Y    fixes the last sentence AND teaches it: "Correct pie spark to PySpark" types it right now and
                      fixes that mishearing automatically from then on (your capital letters are kept).
Note: the word "period" is treated as a full stop, so say "a period of time" as "a stretch of time".
Teach it your words BEFORE dictating: Language library tab > Custom vocabulary (one per line), e.g. PySpark,
Kubernetes, Power BI, Tableau, Six Sigma. These are fed to the speech model as hints, which improves accuracy a lot for
jargon and names. You can also use "Learn by speaking".

14. RESUME HELPER (strong verbs + measurable results)
-----------------------------------------------------
Guided: say "Jarvis, write a resume bullet". It asks 4 short questions, you answer by voice (no wake word needed):
    1 What did you do?                      "worked on a sales dashboard"
    2 What was the goal or problem?         "to automate weekly reporting"      (or skip)
    3 Which tools or methods?               "Power BI"                          (or skip)
    4 What was the measurable result?       "reduced reporting time by 40 percent"
If your answer has no number it asks once more. You get 2 versions, for example:
    Developed a sales dashboard using Power BI to automate weekly reporting, reducing reporting time by 40%
    Reduced reporting time by 40% by developing a sales dashboard using Power BI
The first is copied to the clipboard (say "paste" to insert it) and both are saved to Documents\resume_bullets.txt.
Quick fix of one sentence: "Jarvis, improve bullet helped the team with testing" -> stronger verb + a reminder to add a result.
Need ideas for numbers? "Jarvis, metric ideas": time saved, money saved or earned, scale (users, records, team),
quality (errors, defects, accuracy) and frequency.
How it works: a built-in bank of strong action verbs replaces weak openers (worked on -> Developed, helped -> Supported,
responsible for -> Managed, made -> Created, used -> Leveraged, fixed -> Resolved) and it checks that a number is
present. It follows rules, it does not invent facts: only use numbers that are TRUE and that you can explain in an
interview. For richer rewriting (different wording, tailoring to a job description) send the text to n8n with an AI
node, or paste it into a chat assistant.
