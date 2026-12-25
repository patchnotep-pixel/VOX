'use strict';
// 화면 글자. 기본은 영어, 설정에서 한국어로 바꾼다. 두 언어를 나란히 두어 빠뜨리지 않게 한다.
const T = (() => {
  const W = {
    vox: ['Vox', '복스'], talk: ['Conversation', '대화'], pin: ['Enter the PIN', 'PIN 입력'], back: ['Delete', '지우기'],
    no: ['No', '아니'], yes: ['Yes', '응'], message: ['Message', '메시지'], send: ['Send', '보내기'], halt: ['Stop', '멈추기'],
    voice: ['Voice', '목소리'], mic: ['Microphone', '마이크'], more: ['Modes and settings', '모드와 설정'],
    tasks: ['Tasks', '할 일'], none: ['Tell me what to do.\nI\'ll list it here step by step.', '시킬 일을 말해 봐.\n여기에 하나씩 적어 둘게.'],
    fresh: ['New chat', '새 대화'], model: ['Model', '모델'], have: ['Installed models', '깔려 있는 모델'], cancel: ['Cancel', '그만'], get: ['Get a new one', '새로 받기'],
    which: ['Another model name', '다른 모델 이름'], pull: ['Get', '받기'], checking: ['Checking', '확인하는 중'], warming: ['Loading', '켜는 중'],
    todo: ['to do', '할 예정'], doing: ['in progress', '하는 중'], done: ['done', '끝남'], fail: ['stuck', '막힘'], wait: ['your turn', '네 차례'],
    micno: ['I can\'t use the microphone. Tap the button on the left of the address bar → Website Settings → Microphone, and choose Allow.', '마이크를 못 쓰고 있어. 주소창 왼쪽 버튼 → 웹사이트 설정 → 마이크를 "허용"으로 바꿔 줘.'],
    michttps: ['The microphone only works on the https address.', 'https 주소로 열어야 마이크를 쓸 수 있어.'], micfail: ['The microphone didn\'t start. Tap it again.', '마이크를 켜지 못했어. 다시 눌러 줘.'],
    lost: ['I lost the PC. Trying to reach it again.', 'PC랑 연결이 끊겼어. 다시 잡는 중이야.'], moved: ['I can\'t reach the PC. If VOX was started again, scan the new QR code on the PC.', 'PC에 닿지 않아. VOX를 다시 켰으면 PC에 뜬 새 QR 코드를 찍어 줘.'], away: ['I can\'t reach the PC. Check that VOX is running.', 'PC에 닿지 않아. VOX가 켜져 있는지 봐 줘.'],
    ears: ['I can hear you now. Say “Hey, Vox.”', '이제 들려. “헤이, 복스”라고 불러 줘.'], elsewhere: ['You opened me on another device. Tap the screen to continue here.', '다른 기기에서 나를 불렀어. 여기서 이어 하려면 화면을 눌러 줘.'],
    bye: ['VOX was turned off on the PC. I\'ll be back when it starts again.', 'PC에서 VOX를 껐어. 다시 켜면 돌아올게.'], poke: ['Give me a tap.', '나를 톡 건드려 봐.'],
    call: ['“Hey, Vox”', '“헤이, 복스”'], talkfree: ['Just talk to me.', '그냥 말하면 돼.'], deaf: ['My ears aren\'t working. Type to me instead.', '귀가 고장 났어. 글로 써 줘.'], earswait: ['Getting my ears ready. One moment.', '귀를 준비하고 있어. 조금만 기다려 줘.'],
    again: ['Try again.', '다시 눌러 줘.'], unreachable: ['I can\'t reach the PC. Try again in a moment.', 'PC에 닿지 않아. 잠시 뒤에 다시 해 줘.'],

    copy: ['Copy', '복사'], copied: ['Copied', '복사했어'], latest: ['Go to the latest message', '맨 아래로'],

    build: ['What should I build?', '어떤 앱 만들까?'], change: ['What should I change?', '뭐 바꿀까?'], apps: ['My apps', '내 앱'], newapp: ['New app', '새 앱'], noapps: ['Apps you build show up here.', '만든 앱이 여기에 모여.'],
    stage: ['Your app', '만든 앱'], full: ['Full screen', '전체 화면'], unfull: ['Leave full screen', '전체 화면 닫기'], undo: ['Previous version', '이전 버전'], redo: ['Next version', '다음 버전'], open: ['Open', '열기'], code: ['Code', '코드'],
    ver: ['Version {}', '버전 {}'], nlines: ['{} lines', '{}줄'], writing: ['Writing the code · {} lines', '코드 쓰는 중 · {}줄'], trying: ['Trying it out myself', '내가 먼저 써 보는 중'], fixit: ['Fix it', '고쳐줘'], fixsay: ['The app shows this error. Fix it: {}', '앱에서 이 오류가 나. 고쳐줘: {}'],
    drop2: ['Move to the trash', '휴지통으로'], sure4: ['Trash?', '버릴까?'], s_code: ['Coding model', '코딩 모델'], pickmodel: ['Pick a model', '모델 고르기'],
    needcoder: ['To build apps I need a model that\'s good at coding. The top one suits this PC best.', '앱을 만들려면 코딩 잘하는 모델이 있어야 해. 맨 위에 있는 게 이 PC에 제일 잘 맞아.'],

    settings: ['Settings', '설정'], close: ['Close', '닫기'], language: ['Language', '언어'], star: ['Star on GitHub', 'GitHub에서 스타 누르기'],
    norepo: ['The GitHub address isn\'t set yet. Paste the address of this project.', '아직 GitHub 주소가 없어. 이 프로젝트의 주소를 붙여 넣어 줘.'], save: ['Save', '저장'], repobad: ['That isn\'t a GitHub project address.', 'GitHub 프로젝트 주소가 아니야.'],
    s_voice: ['Voice', '목소리'], who: ['Voice', '누구 목소리'], natural: ['Natural voice', '자연스러운 목소리'], natural2: ['Uses this PC\'s graphics card. Downloads 1.5 GB once. When off, I use a lighter voice.', 'PC 그래픽카드로 말해. 처음 한 번 1.5GB를 받아. 끄면 가벼운 목소리로 말해.'], whohear: ['Tap one to hear it right away.', '누르면 바로 들려줘.'], woman: ['Woman', '여자'], man: ['Man', '남자'], speed: ['Speed', '빠르기'], volume: ['Volume on this phone', '이 폰에서 소리 크기'], chimes: ['Listening sound', '알림 소리'], sample: ['Hear a sample', '들어 보기'],
    s_listen: ['Listening', '듣기'], wake: ['Wait for “Hey, Vox”', '“헤이, 복스”라고 불러야 듣기'], wake2: ['When off, I answer everything I hear.', '끄면 들리는 말마다 대답해.'],
    follow: ['Keep listening after an answer', '대답한 뒤 계속 듣기'], off: ['Off', '안 함'], sec: ['{} seconds', '{}초'], pause: ['Pause that ends a sentence', '말이 끝났다고 보는 틈'],
    short: ['Short', '짧게'], normal: ['Normal', '보통'], long: ['Long', '길게'], laugh: ['Laugh along with me', '내가 웃으면 따라 웃기'],
    s_answer: ['Answers', '대답'], length: ['Length', '길이'], mood: ['Mood', '분위기'], calm: ['Calm', '차분'], wild: ['Playful', '엉뚱'], name: ['Call me', '나를 부를 이름'], nameph: ['Your name', '이름'],
    style: ['How to talk to me', '이렇게 말해 줘'], styleph: ['Example: explain things like I\'m ten', '예: 열 살한테 하듯 설명해 줘'],
    s_work: ['Working on the PC', 'PC에서 일하기'], autotask: ['Switch to Task Mode for big requests', '복잡한 부탁이면 Task Mode로 바꾸기'], askall: ['Ask before every action', '무슨 일이든 하기 전에 묻기'], askall2: ['I always ask before anything risky, even when this is off.', '꺼 둬도 위험한 일은 항상 먼저 물어봐.'], search: ['Search with', '검색 사이트'],
    s_memory: ['Memory', '기억'], remember: ['Remember our conversations', '나눈 대화 기억하기'], facts: ['What I remember about you', '너에 대해 기억하는 것'], nofacts: ['Nothing yet. Say “remember that …”', '아직 없어. “…라고 기억해 줘”라고 말해 봐.'], factph: ['Something to remember', '기억할 것'], add: ['Add', '추가'], drop: ['Forget this', '잊기'],
    erase: ['Erase all conversations and memories', '대화와 기억 전부 지우기'], sure: ['Tap again to erase', '한 번 더 누르면 지워'], erased: ['Erased', '지웠어'],
    mailbox: ['Mailbox', '메일함'], lettertab: ['Letters', '편지'], friendtab: ['Friends', '친구'], goback: ['Back', '뒤로'], team: ['VOX team', 'VOX 개발자 팀'], mailnone: ['No letters yet.', '아직 편지가 없어.'], mailto: ['To {}', '{}에게'], justset: ['Stickers', '스티커'],
    mailwhy: ['Sign in to write letters with your friends\' Voxes.', '로그인하면 친구 복스랑 편지를 주고받을 수 있어.'], gsign: ['Sign in with Google', 'Google로 로그인'], gopen: ['Continue with Google', 'Google로 계속하기'], gonly: ['VOX doesn\'t get your e-mail address, and nobody but your friend can read a letter.', '이메일 주소는 받지 않아. 편지는 받는 친구만 읽을 수 있어.'], numsame: ['A new page will open. Check that it shows this number.', '새 화면이 열리면 이 숫자가 똑같이 보이는지 확인해 줘.'],
    mailwrite: ['Write a letter', '편지 쓰기'], mailfor: ['To', '받는 친구'], who2: ['Choose a friend', '친구 고르기'], letterph: ['What do you want to say?', '하고 싶은 말을 적어 봐.'], mailsend: ['Send', '보내기'], mailsent: ['Your letter is on its way.', '편지를 보냈어!'], reply: ['Reply', '답장'], maildrop: ['Delete', '지우기'], mailsure: ['Tap again', '한 번 더 눌러'],
    askyou: ['{} wants to be friends.', '{}님이 친구가 되고 싶대.'], accept: ['Accept', '좋아'], decline: ['No thanks', '괜찮아'], block: ['Block', '차단'], unblock: ['Unblock', '차단 풀기'], blocked: ['Blocked', '차단한 사람'], unfriend: ['Remove', '친구 끊기'],
    mycode: ['My friend code', '내 친구 코드'], share: ['Share', '보내기'], copied: ['Copied', '복사했어'], sharetext: ['Be my VOX friend! My code is {}', '나랑 복스 친구 하자! 내 코드는 {}'], addfriend: ['Add a friend', '친구 추가'], codeph: ['Friend\'s code', '친구 코드'], waiting: ['Waiting for an answer: {}', '대답을 기다리는 중: {}명'], asked: ['Asked! They\'ll be your friend when they accept.', '물어봤어! 친구가 좋다고 하면 친구가 돼.'], nowfriends: ['You\'re friends now!', '이제 친구야!'], myfriends: ['Friends', '친구'], nofriends: ['No friends yet. Swap codes with someone.', '아직 친구가 없어. 친구랑 코드를 주고받아 봐.'],
    myname: ['Name friends see', '친구에게 보일 이름'], nameph2: ['Your name', '이름'], account: ['Account', '계정'], newcode: ['Get a new friend code', '친구 코드 새로 받기'], mailout: ['Sign out of the mailbox', '메일함 로그아웃'], mailerase: ['Delete my mailbox account and letters', '메일함 계정이랑 편지 다 지우기'], news: ['Letters from the VOX team', '개발자 팀 편지 받기'], news2: ['Looks for news on heyvox.pages.dev a few times a day.', '하루에 몇 번 heyvox.pages.dev에서 새 소식을 확인해.'],
    dress: ['Dress up', '꾸미기'], hats: ['Hats', '모자'], stickers: ['Stickers', '스티커'], stick: ['Sticker', '스티커'], bare: ['Remove all', '다 벗기'],
    stickhow: ['Tap a sticker to put it on. Drag it anywhere, and use the white dot to turn or resize it.', '누르면 붙어. 끌어서 옮기고, 하얀 점으로 돌리거나 키워 봐.'], stickfull: ['That\'s all {} stickers. Take one off to add another.', '스티커 {}개를 다 붙였어. 하나 떼면 또 붙일 수 있어.'],
    set_faces: ['Faces', '표정'], set_food: ['Food', '음식'], set_animals: ['Animals', '동물'], set_sky: ['Sky and weather', '하늘과 날씨'], set_shiny: ['Shiny things', '반짝이'],
    hat_none: ['No hat', '없음'], hat_santa: ['Santa', '산타'], hat_beanie: ['Beanie', '비니'], hat_crown: ['Crown', '왕관'], hat_wizard: ['Wizard', '마법사'], hat_chef: ['Chef', '요리사'], hat_cowboy: ['Cowboy', '카우보이'], hat_party: ['Party', '파티'], hat_cap: ['Cap', '야구 모자'], hat_grad: ['Graduate', '학사모'], hat_frog: ['Frog', '개구리'],
    s_look: ['Look', '모습'], eyes: ['Eyes', '눈 색'], blue: ['Blue', '파랑'], mint: ['Mint', '민트'], violet: ['Violet', '보라'], pink: ['Pink', '분홍'], amber: ['Amber', '호박색'], white: ['White', '하양'],
    motion: ['Movement', '움직임'], lively: ['Lively', '활발'], hands: ['Show hands', '손 보이기'], text: ['Text size', '글자 크기'], small: ['Small', '작게'], large: ['Large', '크게'], huge: ['Huge', '아주 크게'],
    captions: ['Show what we say as text', '주고받는 말을 글로 보이기'], screen: ['Keep the phone screen on', '폰 화면 켜 두기'], doze: ['Fall asleep when nobody talks', '말이 없으면 잠들기'], min: ['After {} min', '{}분 뒤'], never: ['Never', '안 잠'],
    s_chat: ['AI model', 'AI 모델'], chatmodel: ['Model Vox thinks with', '생각하는 모델'],
    s_safe: ['Signing in', '로그인'], stay: ['Stay signed in', '로그인 유지'], h1: ['1 hour', '1시간'], h24: ['1 day', '하루'], h168: ['1 week', '일주일'], newpin: ['Change the PIN', 'PIN 바꾸기'], pinph: ['6 to 8 digits', '숫자 6~8자리'], pinask: ['Every other device has to sign in again.', '다른 기기는 모두 다시 로그인해야 해.'], pinset: ['The PIN is changed', 'PIN을 바꿨어'],
    leave: ['Sign out', '로그아웃'], leaveall: ['Sign out on every device', '모든 기기에서 로그아웃'], sure2: ['Tap again to sign out', '한 번 더 누르면 로그아웃해'],
    s_pc: ['This PC', '이 PC'], rest: ['Free the graphics card when unused', '안 쓸 때 그래픽카드 비워 두기'], norest: ['Never', '안 비움'], status: ['Status', '상태'], s_about: ['About', '정보'], examples: ['What you can say', '이렇게 말해 봐'], source: ['See the source code', '소스 코드 보기'], issue: ['Report a problem', '문제 알리기'], version: ['Version', '버전'],
    reset: ['Reset settings', '설정 처음으로 되돌리기'], sure3: ['Tap again to reset', '한 번 더 누르면 되돌려'], wasreset: ['Reset', '되돌렸어'],
  };
  const EXAMPLES = [['What\'s on my screen?', 'Play some jazz on YouTube', 'Will it rain tomorrow?', 'Open the calculator', 'What\'s in my Downloads folder?', 'Open the text editor and write good morning', 'Set the volume to 40 percent', 'Remember that I love ramen', 'How much memory is free on this PC?'],
    ['화면에 뭐 떠 있어?', '유튜브에서 재즈 틀어줘', '내일 비 와?', '계산기 켜줘', '다운로드 폴더에 뭐 있어?', '메모장 열어서 좋은 아침이라고 적어줘', '소리 40퍼센트로 해줘', '나 라면 좋아하는 거 기억해', 'PC 메모리 얼마나 남았어?']];
  const BUILDS = [['A to-do list', 'A snake game', 'A tip calculator', 'A workout timer', 'A drawing pad', 'A habit tracker'], ['할 일 목록', '뱀 게임', '더치페이 계산기', '운동 타이머', '그림판', '습관 기록장']];
  let ko = document.documentElement.lang === 'ko';
  const t = (key, fill) => W[key][ko ? 1 : 0].replace('{}', fill ?? '');
  function paint(root = document) {
    for (const e of root.querySelectorAll('[data-t]')) e.textContent = t(e.dataset.t);
    for (const e of root.querySelectorAll('[data-l]')) e.setAttribute('aria-label', t(e.dataset.l));
    for (const e of root.querySelectorAll('[data-p]')) e.placeholder = t(e.dataset.p);
  }
  function use(code) { if ((code === 'ko') === ko) return false; ko = code === 'ko'; document.documentElement.lang = code; paint(); return true; }
  document.addEventListener('DOMContentLoaded', () => paint());
  return {t, use, paint, examples: () => EXAMPLES[ko ? 1 : 0], builds: () => BUILDS[ko ? 1 : 0]};
})();
