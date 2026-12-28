# Making VOX skills

A skill is one `.voxskill` file (JSON). When you say one of its phrases, Vox runs it. [한국어](skills.ko.md)

## The file

```json
{
  "vox_skill": 1,
  "id": "dice",
  "name": {"en": "Dice", "ko": "주사위"},
  "about": {"en": "Rolls one or more dice.", "ko": "주사위를 하나 또는 여러 개 굴려."},
  "version": "1.0.0",
  "author": "you",
  "kind": "js",
  "say": {"en": ["roll a die", "roll {count} dice"], "ko": ["주사위 굴려", "주사위 {count}개 굴려"]},
  "inputs": {"count": {"en": "How many", "ko": "몇 개"}},
  "needs": [],
  "limit": 60,
  "code": "const n = Number(vox.input.count) || 1; return {say: vox.t(`You rolled ${1 + Math.floor(Math.random() * 6)}.`, `${1 + Math.floor(Math.random() * 6)} 나왔어!`)};"
}
```

| Field | Rule |
|---|---|
| `vox_skill` | Always `1`. |
| `id` | 2 to 40 small letters, numbers and `-`. An official skill's id can't be reused. |
| `name`, `about` | Text, or `{"en": …, "ko": …}`. Name up to 40 letters, about up to 240. |
| `version` | Like `1.0` or `1.0.0`. |
| `kind` | `steps`, `js` or `python`. |
| `say` | Up to 12 phrases per language, 2 to 60 letters each. `{name}` marks an input. A phrase needs real words, not only inputs. |
| `inputs` | Up to 4, named with small letters, each with a short description. |
| `needs` | For `js` and `python`: the kinds of jobs the skill wants (see below). For `steps` VOX works it out from the steps. |
| `limit` | Seconds before the skill is stopped, 5 to 300. Default 60. |

## Three kinds

**`steps`** is the safest. It is a list of up to 12 of Vox's own tools, run in order, for example
`{"do": "open_url", "url": "https://example.com"}` or `{"do": "volume", "action": "set", "percent": 30}`.
Inputs can be used inside text values: `{"do": "web_search", "query": "{topic}"}`. Skills made by talking are always this kind.

Tools: `open_app`, `close_app`, `open_url`, `web_search`, `play_video`, `browser`, `type_text`, `press_keys`, `click`, `scroll`, `move_mouse`, `look_screen`, `find_files`, `list_folder`, `open_file`, `read_file`, `write_file`, `move_file`, `copy_file`, `make_folder`, `trash_file`, `volume`, `media`, `terminal_run`, `terminal_setup`, `terminal_type`, `terminal_choose`, `terminal_key`, `terminal_read`, `remember`, `recall`, `system_info`, `power`.

**`js`** runs in a sandbox inside the VOX window on the PC (a worker in a sandboxed frame). It has no internet, no files and no VOX page. The code is the body of an async function; `return` ends it. It gets one object, `vox`:

| | |
|---|---|
| `vox.input` | The inputs the user said, for example `vox.input.count`. Missing ones are absent. |
| `vox.lang` | `"en"` or `"ko"`. |
| `vox.t(en, ko)` | Picks the text for the current language. |
| `await vox.do(tool, args)` | Asks Vox to use one tool, as in `steps`. Safety settings apply. |
| `await vox.ask(question)` | Asks the user yes or no. Returns `true` or `false`. |
| `await vox.say(text)` | Says something while the skill keeps running. |
| `await vox.look(question)` | Asks about what is on the screen. |
| `await vox.files(path)` | Lists a folder. |

Return a text to say, or `{say, detail, emotion}`. `emotion` is one of `happy`, `success`, `idle`, `curious`, `surprised`, `confused`, `error`, `laughing`.

**`python`** can do anything on the PC, so it can't be added from the phone. Put the file in the skills folder on the PC (the Skills screen shows where) and turn on Python skills in Settings › Safety. The code gets the same `vox` object, without `await`.

## Permissions

`needs` can hold: `look` (see the screen), `files` (find and read files), `change` (move, rename, delete files), `apps` (apps and websites), `hands` (mouse and keyboard), `terminal`, `power` (switch the PC off or restart it). The user sees them before adding the skill and can switch each one off later. Everything a skill does still goes through Vox's safety settings: Hands off, the job switches, locked folders and the activity log.

## Testing

- **Test run**: in Skills › My skills, open a skill and press **Test run**. Nothing is done on the PC; you see the list of what the skill would ask Vox to do, and what it would say.
- **Safety check**: when you add a skill from a file, VOX checks it first. It warns about code that tries to reach the internet, builds code from text, hides scrambled text, mentions program downloads or delete commands, or asks for the terminal, power or file changes. A skill with a serious warning can still be added, but the button says **Add anyway**.
- A broken file is listed under Skills with the reason.

## Sharing

Open a skill and press **Save file**, then send the `.voxskill` file. The other person adds it with **Add from a file**.
