"""대화 쪽에서 스킬을 다루는 곳. 설치, 켜고 끄기, 권한, 돌리기, 말로 만들기. 7.0.0."""
import asyncio
import json
import os
import re
import secrets
import time

from .brain import INFO, TOOLS, NeedUser, finished, steps_schema
from .desktop import ToolError
from .lang import L, words
from .link import tell
from .rings import jong
from .shield import GRANTED, KIND, KINDS, WHO, kind_name, planned
from .skills import Bad, SkillBook, check, fill, python_args, scan

# 말로 만든 스킬이 못 하는 일: PC 끄기, 지우기, 터미널. 모델에 묻기 전에 바로 알려 준다
NOSKILL = re.compile(r'(?:컴퓨터|컴|PC|피씨)\s*(?:를|을)?\s*(?:꺼|끄|종료|재시작|재부팅)|전원\s*(?:꺼|끄)|shut\s?down|restart|reboot|turn\s+off\s+(?:the\s+|my\s+)?(?:pc|computer)'
                     r'|지워|지우|삭제|휴지통|비워|delete|erase|remove\s+(?:all|every|the\s+files)|trash|wipe|터미널|명령어|terminal|command\s+line|powershell|\bcmd\b', re.I)
MAKE = re.compile(r'(?:스킬|skill)\S*\s*(?:을|를|하나|좀|새로)?\s*(?:만들|짜|추가해|add\b|make\b|create\b|build\b)|(?:make|create|build|add)\s+(?:me\s+)?(?:a\s+|an\s+|new\s+)*skill', re.I)
OUT_MAX = 4000


def short(v, n=OUT_MAX):
    if isinstance(v, str):
        return v[:n]
    try:
        text = json.dumps(v, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(v)[:n]
    return v if len(text) <= n else text[:n]


class Skilled:
    SKILLS = {'skills', 'skill-add', 'skill-check', 'skill-install', 'skill-on', 'skill-grant', 'skill-drop', 'skill-export', 'skill-run', 'skill-try'}

    def skills_ready(self, home):
        self.book, self.boxes, self.skill_stop = SkillBook(home, self.set), {}, ''

    # ------------------------------------------------ 화면에서 온 것
    async def skill_message(self, m):
        t, sid = m.get('t'), str(m.get('id', ''))[:40]
        try:
            if t == 'skills':
                pass
            elif t == 'skill-add':
                s = self.book.add(sid, [k for k in m.get('granted') or [] if k in KINDS])
                self.shield.ledger.add('phone', {'what': L(f'Added the skill {s["name"]["en"]}', f'{s["name"]["ko"]} 스킬 추가')}, 'setting')
                self.badge('gallery')
            elif t == 'skill-check':                      # 파일을 받았다. 넣기 전에 무엇을 하는 스킬인지 보여 준다
                s = check(str(m.get('text', ''))[:200000])
                if s['id'] in self.book.official:
                    raise Bad(L('An official skill already uses that id.', '공식 스킬이 이미 그 id를 쓰고 있어.'))
                await self.send(t='skill-check', ok=True, skill=self.book.view(s | {'official': False}), replace=s['id'] in self.book.mine, steps=self.spell_steps(s), scan=scan(s))
                return
            elif t == 'skill-try':                        # 시험 실행: PC에는 아무것도 안 하고, 무엇을 할지만 적어 보여 준다
                s = self.book.get(sid)
                if not s:
                    raise Bad(L('That skill isn\'t there any more.', '그 스킬이 없어졌어.'))
                await self.send(t='skill-try', id=sid, **await self.try_skill(s))
                return
            elif t == 'skill-install':
                s = self.book.install(str(m.get('text', ''))[:200000], [k for k in m.get('granted') or [] if k in KINDS])
                self.shield.ledger.add('phone', {'what': L(f'Installed the skill {s["name"]["en"]}', f'{s["name"]["ko"]} 스킬 설치')}, 'setting')
                self.badge('swap')
            elif t == 'skill-on':
                self.book.toggle(sid, m.get('on') is True)
            elif t == 'skill-grant' and m.get('kind') in KINDS:
                self.book.grant(sid, m['kind'], m.get('on') is True)
            elif t == 'skill-drop':
                s = self.book.get(sid)
                self.book.drop(sid)
                if s:
                    self.shield.ledger.add('phone', {'what': L(f'Removed the skill {s["name"]["en"]}', f'{s["name"]["ko"]} 스킬 지움')}, 'setting')
            elif t == 'skill-export':
                name, text = self.book.export(sid)
                await self.send(t='skill-file', name=name, text=text)
                self.badge('swap')
                return
            elif t == 'skill-run':
                s = self.book.get(sid)
                said = next((p for p in s['say'][self.set['lang']] + s['say']['en'] + s['say']['ko'] if '{' not in p), None) if s else None
                if said and self.book.runnable(s) and not self.job:     # 입력이 없는 말로만 누를 수 있다
                    self.job = asyncio.create_task(self._run(said, True))
                return
        except Bad as e:
            await self.send(t='skill-check', ok=False, why=str(e)) if t == 'skill-check' else await self.send(t='skill-error', why=str(e))
            return
        await self.skills_show()

    async def skills_show(self):
        runs = {}
        for r in self.shield.ledger.recent(400):
            if r['who'].startswith('skill:') and r['result'] == 'run':
                runs.setdefault(r['who'][6:], []).append(r['at'])
        mine = [self.book.view(s, runs.get(s['id'], ())) for s in self.book.installed()]
        gallery = [self.book.view(s) for sid, s in self.book.official.items() if sid not in self.book.state]
        await self.send(t='skills', mine=mine, gallery=gallery, kinds={k: kind_name(k) for k in KINDS}, folder=str(self.book.dir), broken=[f'{n}: {w}' for n, w in self.book.broken][:10])

    def spell_steps(self, s):
        if s['kind'] != 'steps':
            return []
        from .shield import planned
        return [planned(x) for x in s['steps']]

    # ------------------------------------------------ 돌리기
    async def use_skill(self, s, inputs, text, aloud):
        """스킬 하나를 돌리고 결과를 말한다. 허락한 종류만, 시킨 쪽은 skill:<id>로 기록된다."""
        w, g = WHO.set(f'skill:{s["id"]}'), GRANTED.set(self.book.granted(s))
        self.shield.ledger.add(f'skill:{s["id"]}', {'what': L(f'Skill: {s["name"]["en"]}', f'스킬: {s["name"]["ko"]}')}, 'run')
        emotion, line, detail = 'success', finished(), ''
        self.skill_stop = ''      # 안전 설정에 막히거나 네가 거절하면 그 까닭을 그대로 말한다
        try:
            if s['kind'] == 'steps':
                steps = [{k: fill(v, inputs) for k, v in x.items()} for x in s['steps']]
                results, refused = await self.brain.act(text, steps, self, fixed=True)
                if refused:
                    emotion, line = 'idle', L('Okay, I stopped there.', '알았어, 거기서 멈췄어.')
                elif results and not results[-1][1]:
                    emotion, line = 'error', results[-1][2]
                elif any(x['do'] in INFO for x, _, _ in results):
                    emotion, line, detail = await self.brain.report(text, results)
            else:
                out = await (self.run_box(s, inputs, text) if s['kind'] == 'js' else self.run_python(s, inputs, text))
                if isinstance(out, dict):
                    emotion = out.get('emotion') if out.get('emotion') in ('happy', 'success', 'idle', 'curious', 'surprised', 'confused', 'error', 'laughing') else 'success'
                    line, detail = str(out.get('say') or line)[:600], str(out.get('detail') or '')[:4000]
                elif out not in (None, ''):
                    line = str(out)[:600]
        except NeedUser as e:
            emotion, line = 'confused', str(e)
        except (ToolError, Bad) as e:
            emotion, line = 'error', str(e)
        except asyncio.TimeoutError:
            emotion, line = 'error', L(f'The skill "{s["name"]["en"]}" took too long, so I stopped it.', f'"{s["name"]["ko"]}" 스킬이 너무 오래 걸려서 멈췄어.')
        finally:
            WHO.reset(w)
            GRANTED.reset(g)
        await self.say(line, emotion, detail)

    def step_from(self, tool, args):
        """스킬이 부탁한 도구 하나를 VOX의 걸음으로. 모양이 틀리면 Bad."""
        if tool not in TOOLS or tool == 'talk' or not isinstance(args, dict):
            raise Bad(L(f'VOX has no tool called "{str(tool)[:40]}".', f'VOX에는 "{str(tool)[:40]}" 도구가 없어.'))
        step = {'do': tool}
        for key, rule in TOOLS[tool].items():
            v = args.get(key)
            if v is None and rule.get('type') == 'boolean':
                continue
            if rule.get('type') == 'string' and isinstance(v, str) and len(v) <= 2000 and ('enum' not in rule or v in rule['enum']) \
                    or rule.get('type') == 'integer' and type(v) is int or rule.get('type') == 'boolean' and isinstance(v, bool):
                step[key] = v
            else:
                raise Bad(L(f'"{tool}" needs a proper "{key}".', f'"{tool}"에 "{key}" 값이 제대로 필요해.'))
        return step

    def dry_op(self, plan, op, args):
        """시험 실행 중의 부탁. 하지 않고 적고, 그럴듯한 빈 대답을 돌려준다."""
        args = args if isinstance(args, dict) else {}
        if op == 'do':
            try:
                plan.append(planned(self.step_from(args.get('tool'), args.get('args') or {})))
            except (Bad, ToolError) as e:
                plan.append(L(f'(would fail: {e})', f'(안 될 일: {e})'))
            return L('(test run: nothing was done)', '(시험 실행: 아무것도 안 했어)')
        if op == 'ask':
            plan.append(L('Ask you: ', '너한테 묻기: ') + str(args.get('text', ''))[:200])
            return True
        if op == 'say':
            plan.append(L('Say: ', '말하기: ') + str(args.get('text', ''))[:200])
            return True
        if op == 'files':
            plan.append(L('Look at the files in ', '파일 보기: ') + str(args.get('path', ''))[:200])
            return []
        raise Bad(L('VOX doesn\'t know that request.', 'VOX가 모르는 부탁이야.'))

    async def skill_op(self, s, text, op, args):
        """스킬이 VOX에 부탁한 것 하나. 돌려주는 값은 JSON으로 보낼 수 있는 것."""
        args = args if isinstance(args, dict) else {}
        if op == 'do':
            step = self.step_from(args.get('tool'), args.get('args') or {})
            try:
                results, refused = await self.brain.act(text, [step], self, fixed=True)
            except NeedUser as e:
                self.skill_stop = str(e)
                raise
            if refused:
                self.skill_stop = L('Okay, I stopped there.', '알았어, 거기서 멈췄어.')
                raise Bad(L('You said no.', '네가 안 된다고 했어.'))
            if not results or not results[-1][1]:
                raise Bad(results[-1][2] if results else L('It didn\'t work.', '안 됐어.'))
            return short(results[-1][2])
        if op == 'ask':
            return await self.confirm(L(f'The skill "{s["name"]["en"]}" asks: ', f'"{s["name"]["ko"]}" 스킬이 물어봐: ') + str(args.get('text', ''))[:300])
        if op == 'say':
            await self.say(str(args.get('text', ''))[:300], 'idle', aside=True)
            return True
        if op == 'files':
            step = {'do': 'list_folder', 'path': str(args.get('path', ''))[:300]}
            verdict, why = self.shield.check(step)
            if verdict == 'no':
                self.shield.log(step, 'blocked', why)
                self.skill_stop = why
                raise Bad(why)
            if verdict == 'ask' and not await self.confirm(L(f'Can I look in {step["path"]}?', f'{step["path"]} 안을 봐도 돼?')):
                raise Bad(L('You said no.', '네가 안 된다고 했어.'))
            items = await asyncio.to_thread(self.listing, step['path'])
            self.shield.log(step, 'done')
            return items
        raise Bad(L('Unknown request.', '모르는 부탁이야.'))

    def listing(self, path):
        pc = self.brain.pc
        p = pc.path(path)
        if not p.is_dir():
            raise ToolError(L('That\'s a file, not a folder.', '폴더가 아니라 파일이야.'))
        out = []
        for x in sorted(p.iterdir(), key=lambda x: x.name.lower()):
            if pc.secret(x.name) or self.shield.locked(x):
                continue
            try:
                st = x.lstat()
            except OSError:
                continue
            out.append({'name': x.name, 'folder': x.is_dir(), 'size': st.st_size if x.is_file() else 0, 'changed': round(st.st_mtime), 'path': pc.show(x)})
            if len(out) >= 500:
                break
        return out

    # JS: PC의 VOX 창 안에서 돈다(web/skillbox.js, vox/host.py의 /box/)
    async def try_skill(self, s):
        """시험 실행. 입력에는 <이름>을 넣는다. 스킬이 부탁하는 일은 하지 않고 적기만 한다."""
        inputs = {k: f'<{k}>' for k in s.get('inputs') or {}}
        if s['kind'] == 'steps':
            return {'ok': True, 'plan': [planned({k: fill(v, inputs) for k, v in x.items()}) for x in s['steps']], 'value': ''}
        if s['kind'] == 'python':
            return {'ok': False, 'plan': [], 'value': L('Python skills can\'t be test-run, because they can do anything on the PC.', '파이썬 스킬은 PC에서 무엇이든 할 수 있어서 시험 실행을 못 해.')}
        plan = []
        try:
            out = await self.run_box(s, {}, '', plan)        # 입력 없이 불렀을 때처럼
            return {'ok': True, 'plan': plan[:40], 'value': str(out.get('say') if isinstance(out, dict) else out or '')[:300]}
        except (Bad, NeedUser, asyncio.TimeoutError) as e:
            return {'ok': False, 'plan': plan[:40], 'value': str(e) or L('It took too long.', '너무 오래 걸렸어.')}

    async def run_box(self, s, inputs, text, dry=None):
        run, loop = secrets.token_hex(8), asyncio.get_running_loop()
        box = self.boxes[run] = {'s': s, 'text': text, 'end': loop.create_future(), 'hi': loop.create_future(), 'ops': 0, 'lock': asyncio.Lock(),
                                 'who': WHO.get(), 'granted': GRANTED.get(), 'dry': dry}
        try:
            tell('box', m={'t': 'run', 'run': run, 'code': s['code'], 'input': inputs, 'lang': self.set['lang'], 'limit': s['limit']})
            try:
                await asyncio.wait_for(asyncio.shield(box['hi']), 6)
            except asyncio.TimeoutError:
                raise Bad(L('This skill runs inside the VOX window on the PC, and that window isn\'t answering. Open VOX on the PC and try again.',
                            '이 스킬은 PC의 VOX 창 안에서 돌아가는데, 창이 대답을 안 해. PC에서 VOX를 열고 다시 해 줘.'))
            ok, value = await asyncio.wait_for(asyncio.shield(box['end']), s['limit'] + 5)
            if not ok and self.skill_stop:
                raise NeedUser(self.skill_stop)
            if not ok:
                raise Bad(L(f'The skill "{s["name"]["en"]}" ran into a problem: {str(value)[:200]}', f'"{s["name"]["ko"]}" 스킬에 문제가 생겼어: {str(value)[:200]}'))
            return value
        finally:
            self.boxes.pop(run, None)
            tell('box', m={'t': 'kill', 'run': run})

    async def box_message(self, m):
        """VOX 창의 칸에서 온 것: hi(시작함), op(부탁), end(끝)."""
        run, box = str(m.get('run', '')), self.boxes.get(str(m.get('run', '')))
        if not box:
            return
        page = str(m.get('page', ''))[:40]
        if box.get('page') and page != box['page']:            # 창이 두 군데 열려 있다. 먼저 대답한 곳에서만 돈다
            if m.get('hi') is True:
                tell('box', m={'t': 'kill', 'run': run, 'page': page})
            return
        if m.get('hi') is True and not box['hi'].done():
            box['page'] = page
            box['hi'].set_result(True)
        elif m.get('end') is True and not box['end'].done():
            box['end'].set_result((m.get('ok') is True, m.get('value')))
        elif isinstance(m.get('op'), str) and type(m.get('n')) is int:
            box['ops'] += 1
            if box['ops'] > 300:                    # 끝없이 부탁하는 스킬
                if not box['end'].done():
                    box['end'].set_result((False, L('it asked for too many things', '부탁을 너무 많이 했어')))
                return
            asyncio.create_task(self._box_op(box, m))

    async def _box_op(self, box, m):
        run = next((k for k, v in self.boxes.items() if v is box), None)
        async with box['lock']:                     # 한 번에 하나씩
            WHO.set(box['who'])
            GRANTED.set(box['granted'])
            try:
                ok, value = True, self.dry_op(box['dry'], m['op'], m.get('args')) if box['dry'] is not None else await self.skill_op(box['s'], box['text'], m['op'], m.get('args'))
            except NeedUser as e:
                ok, value = False, str(e)
            except (Bad, ToolError) as e:
                ok, value = False, str(e)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                ok, value = False, type(e).__name__
            if run in self.boxes:
                tell('box', m={'t': 'ret', 'run': run, 'n': m['n'], 'ok': ok, 'value': value})

    # 파이썬: 따로 된 프로세스. 무엇이든 할 수 있으니 PC에 직접 넣고 설정에서 켠 것만
    async def run_python(self, s, inputs, text):
        if not self.set['pyskills']:
            raise Bad(L('Python skills are turned off in Settings › Safety.', '설정 › 안전에서 파이썬 스킬을 꺼 뒀어.'))
        env = {k: v for k, v in os.environ.items() if k in ('PATH', 'HOME', 'USERPROFILE', 'SYSTEMROOT', 'TEMP', 'TMP', 'LANG', 'APPDATA', 'LOCALAPPDATA')}
        proc = await asyncio.create_subprocess_exec(*python_args(s['code']), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, cwd=str(self.book.dir), env=env, limit=1 << 20)
        try:
            proc.stdin.write((json.dumps({'input': inputs, 'lang': self.set['lang']}) + '\n').encode())
            await proc.stdin.drain()

            async def talk():
                ops = 0
                while line := await proc.stdout.readline():
                    try:
                        m = json.loads(line)
                    except ValueError:
                        continue
                    if m.get('t') == 'end':
                        return m.get('ok') is True, m.get('value')
                    ops += 1
                    if ops > 300:
                        return False, L('it asked for too many things', '부탁을 너무 많이 했어')
                    try:
                        ok, value = True, await self.skill_op(s, text, m.get('op'), m.get('args'))
                    except (NeedUser, Bad, ToolError) as e:
                        ok, value = False, str(e)
                    proc.stdin.write((json.dumps({'ok': ok, 'value': value}, ensure_ascii=False, default=str) + '\n').encode())
                    await proc.stdin.drain()
                return False, L('it stopped without an answer', '대답 없이 끝났어')
            ok, value = await asyncio.wait_for(talk(), s['limit'])
            if not ok and self.skill_stop:
                raise NeedUser(self.skill_stop)
            if not ok:
                raise Bad(L(f'The skill "{s["name"]["en"]}" ran into a problem: {str(value)[:200]}', f'"{s["name"]["ko"]}" 스킬에 문제가 생겼어: {str(value)[:200]}'))
            return value
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()

    # ------------------------------------------------ 말로 만들기
    async def make_skill(self, text):
        """"~하는 스킬 만들어 줘". 모델이 steps 스킬을 짜고, 무엇을 하는지 읽어 준 뒤 허락받고 저장한다."""
        if NOSKILL.search(text):
            raise Bad(L('Skills I make by talking can\'t turn the PC off, delete files or use the terminal, so they stay safe to run any time. Ask me directly when you need that.',
                        '말로 만드는 스킬은 언제 돌려도 안전하게 PC 끄기, 파일 지우기, 터미널은 못 해. 그건 그때그때 나한테 직접 부탁해 줘.'))
        schema = {'type': 'object', 'required': ['name', 'phrases', 'steps'], 'properties': {'cant': {'type': 'string'},
            'name': {'type': 'string'}, 'phrases': {'type': 'array', 'minItems': 1, 'maxItems': 4, 'items': {'type': 'string'}},
            'steps': steps_schema('talk', 'power', 'terminal_run', 'terminal_setup', 'terminal_type', 'terminal_choose', 'terminal_key', 'trash_file')['properties']['steps']}}
        system = L('You turn a request into a VOX skill. A skill is a short fixed list of PC steps that runs when the user says one of its phrases. '
                   'name: 2-4 words. phrases: what the user will say to start it, short and natural, in the language of the request. '
                   'steps: the PC actions in order, using only the given tools. A website or web service is open_url with its real address; open_app is only for programs on the PC. '
                   'Never invent files or addresses the user didn\'t mention, except the well-known address of a site they named. '
                   'If the given tools can\'t really do what was asked, put a short reason in cant and give a single look_screen step.',
                   '부탁을 VOX 스킬로 바꿔. 스킬은 사용자가 정한 말을 하면 도는, 짧고 정해진 PC 단계 목록이야. '
                   'name: 2~4단어 이름. phrases: 사용자가 스킬을 부를 때 할 짧고 자연스러운 말, 부탁한 언어로. '
                   'steps: 순서대로 할 PC 동작, 주어진 도구만 써. 웹사이트나 웹 서비스는 진짜 주소로 open_url, open_app은 PC에 깔린 프로그램만. '
                   '사용자가 말하지 않은 파일이나 주소는 지어내지 마. 이름을 댄 사이트의 잘 알려진 주소는 괜찮아. '
                   '주어진 도구로 정말 할 수 없는 부탁이면 cant에 짧은 까닭을 쓰고 look_screen 한 걸음만 줘.')
        shots = [(L('make a skill: when I say study time, play lofi music on YouTube and set the volume to 30', '스킬 만들어 줘: 공부 시간이라고 하면 유튜브에서 로파이 틀고 볼륨 30으로'),
                  {'name': L('Study time', '공부 시간'), 'phrases': [L('study time', '공부 시간')], 'steps': [{'do': 'play_video', 'query': 'lofi hip hop study music'}, {'do': 'volume', 'action': 'set', 'percent': 30}]}),
                 (L('when I say let\'s check mail, open Gmail', '메일 보자고 하면 지메일 열어 주는 스킬'),
                  {'name': L('Check mail', '메일 보기'), 'phrases': [L('let\'s check mail', '메일 보자'), L('check mail', '메일 확인')], 'steps': [{'do': 'open_url', 'url': 'https://mail.google.com'}]})]
        msgs = [{'role': 'system', 'content': system}]
        for q, a in shots:
            msgs += [{'role': 'user', 'content': q}, {'role': 'assistant', 'content': json.dumps(a, ensure_ascii=False)}]
        out = await self.brain.ask(self.brain.mind, msgs + [{'role': 'user', 'content': text}], schema, temperature=.2)
        steps = out.get('steps') if isinstance(out.get('steps'), list) else []
        if str(out.get('cant') or '').strip() or not steps or len(steps) > 2 and len({json.dumps(x, sort_keys=True) for x in steps}) == 1:
            raise Bad(L('I couldn\'t turn that into a skill with the things I can do on the PC. Try saying the steps one by one, like "open YouTube and set the volume to 30".',
                        '내가 PC에서 할 수 있는 걸로는 그걸 스킬로 못 만들겠어. "유튜브 열고 볼륨 30으로"처럼 할 일을 하나씩 말해 줘.'))
        name = re.sub(r'\s+', ' ', str(out.get('name') or '')).strip()[:40] or L('My skill', '내 스킬')
        sid = (re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:28] or 'skill') + '-' + secrets.token_hex(2)
        if not re.match(r'[a-z0-9]', sid):
            sid = 'my-' + sid
        lang = self.set['lang']
        data = {'vox_skill': 1, 'id': sid, 'name': {lang: name}, 'about': {lang: text[:240]}, 'version': '1.0', 'author': L('You', '나'), 'kind': 'steps',
                'say': {lang: [p for p in (re.sub(r'\s+', ' ', str(x)).strip()[:60] for x in out.get('phrases') or []) if len(p) >= 2][:4]}, 'steps': out.get('steps') or []}
        s = check(data)
        clash = next((x for x in self.book.installed() if self.book.runnable(x) and any(p.lower() in (y.lower() for y in x['say']['en'] + x['say']['ko']) for p in s['say'][lang])), None)
        if clash:
            raise Bad(L(f'The skill "{clash["name"]["en"]}" already starts with those words. Try other words.', f'"{clash["name"]["ko"]}" 스킬이 이미 그 말로 시작해. 다른 말로 해 줘.'))
        from .shield import planned
        plan = ' / '.join(f'{i + 1}. {planned(x)}' for i, x in enumerate(s['steps']))
        say = ', '.join(f'"{p}"' for p in s['say'][lang])
        rago = '이라고' if lang == 'ko' and jong(s['say'][lang][-1][-1]) else '라고'      # "퇴근"이라고 / "공부 시간"이라고 / "영화 보자"라고
        question = L(f'I made the skill "{name}". When you say {say}, I\'ll do this: {plan}. It can use: {", ".join(kind_name(k) for k in s["needs"]) or "nothing on the PC"}. Save it?',
                     f'"{name}" 스킬을 만들었어. {say}{rago} 하면 이렇게 할게: {plan}. 쓰는 권한: {", ".join(kind_name(k) for k in s["needs"]) or "PC 권한 없음"}. 저장할까?')
        if not await self.confirm(question, wait=120):
            return 'idle', L('Okay, I didn\'t save it.', '알았어, 저장 안 했어.')
        self.book.install(json.dumps(s, ensure_ascii=False), s['needs'])
        self.shield.ledger.add(WHO.get(), {'what': L(f'Made the skill {name}', f'{name} 스킬 만듦')}, 'setting')
        self.badge('smith')
        asyncio.create_task(self.skills_show())
        return 'success', L(f'Saved! Say {say} any time. You can change or remove it in Skills.', f'저장했어! 언제든 {say}{rago} 말해. 스킬 메뉴에서 바꾸거나 지울 수 있어.')
