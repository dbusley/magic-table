"""coach.py with a stand-in model server (spec 065). No real model server is asked: every address is
a stand-in's, also the two that pilot.py takes for itself.

coach_views.json holds 57 views of a person's seat from games of RandomGamesTest, each with the
lines that the table printed for it, and the deck of that seat. To make it again: play games as
that test does (RandomGamesTest$Seeded, -Dfuzz=true, referee "admin 1 2"), seeds 1000 to 1079 with
two of the decks each, and 1500 to 1503 in Brawl and commander. Then keep views until every kind of
question, every guardrail and every row of "When one move is left" that came up is there twice, and
leave out an attack or a block that was only asked again. A game may differ on another computer.
Its last three views are of an own spell on the stack, with none, one and two other cards to cast.
They are from games against Forge's AI in which a script had the seat, tapped one or two lands by
hand and then cast, seeds 2021 to 2032. board is the last board that the table had printed before a
choose or order question: a pilot remembers it.
Under seat_views are the lines that SeatText.java writes for each view of seat_views.json."""

import copy, http.server, json, os, re, shutil, signal, sys, tempfile, threading, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import coach, pilot, play
import test_pilot  # its stand-ins, as a module, so that its tests are not run from here

WAIT = test_pilot.WAIT
# pilot.py's guard, but for coach.py. It also writes down every connection, refuses one to the two
# real addresses, and says when it is about to start.
GUARD = test_pilot.GUARD.replace(
    "sys.argv[0] = os.path.join(root, 'pilot.py')",
    """import bench, pilot
def hook(event, args):
    if event == 'socket.connect':
        if args[1][1] in (1234, 11434):
            raise RuntimeError('a test must not reach a real model server')
        if os.environ.get('CONNECTS'):
            with open(os.environ['CONNECTS'], 'a') as f:
                f.write('%s %s\\n' % args[1][:2])
sys.addaudithook(hook)
os.write(2, b'ready\\n')
sys.argv[0] = os.path.join(root, 'coach.py')""",
)

MODEL = test_pilot.MODEL
HEADING = 'Worked out for you (exact, but ignores tricks they may hold):'
NOTHING = {'problem': 'There is nothing to advise on.'}
NO_MATH = {'problem': 'There is no combat math for this question.'}
UNREADABLE = {'problem': 'The question could not be read.'}
NO_ANSWER = {'problem': 'The model gave no usable answer.'}
ATTACK_WINS = 'Attacking with everything wins the game unless they have a trick.'
WINS = 'This can win the game this turn, unless they have a trick.'
OTHERS = "This is the only move left after the table's checks."
LAND = 'Play a land first. You can do the rest afterwards.'


def saved(name):
    with open(os.path.join(ROOT, 'tests', name), encoding='utf-8') as f:
        return json.load(f)


def real():
    """Every saved view: (name, view, the lines the table printed for it)."""
    made = saved('coach_views.json')
    r = [(f'{x["game"]} {x["view"].get("line")}', x['view'], x['printed']) for x in made['views']]
    r += [(n, v[0], made['seat_views'].get(n)) for n, v in saved('seat_views.json').items()]
    return r


def with_choices():
    return [
        (n, v) for n, v, _ in real() if v['question'].get('choices') and not coach._problem(v)
    ]


# ---------- views made by hand ----------
RULES = {
    'Test Field': ('', 'Basic Land - Forest', '({T}: Add {G}.)'),
    'Test Bear': ('{1}{G}', 'Creature - Bear', 'Sample rules text.'),
    'Test Wall': ('{G}', 'Creature - Wall', 'Defender'),
    'Shock': ('{R}', 'Instant', 'Shock deals 2 damage to any target.'),
    'Test Blaze': ('{X}{R}', 'Sorcery', 'Test Blaze deals X damage to any target.'),
    'Test Ogre': ('{3}{R}', 'Creature - Ogre', 'Menace'),
}


def card(id, name, zone='Hand', mine=True, **more):
    kind = RULES.get(name, ('', '', ''))[1]
    c = dict(id=id, name=name, zone=zone, mine=mine, land='Land' in kind)
    if 'Creature' in kind:
        c.update(creature=True, power=2, toughness=2)
    return dict(c, **more)


def field(id, name, mine=True, **more):
    return card(id, name, 'Battlefield', mine, **more)


def choice(id, kind, c=None, **more):
    x = dict(id=id, kind=kind, **more)
    if c:
        x['card'] = c
    elif kind in ('pass', 'ok', 'next', 'turn'):
        x['label'] = kind
    return x


def texts(*labels):
    return [choice(f'#{i}', 'text', label=x) for i, x in enumerate(labels)]


def view(kind, choices, title='', lo=1, hi=1, **more):
    # a copy, so that a test that changes a view does not change the next one
    q = dict(kind=kind, title=title, min=lo, max=hi, choices=copy.deepcopy(choices))
    you = dict(name='Ada', life=20, library=50, handSize=len(more.get('hand', [])))
    them = dict(name='Ben', life=20, library=50, handSize=3)
    you.update(more.pop('you', {}))
    them.update(more.pop('them', {}))
    v = dict(turn=3, phase='MAIN1', yourTurn=True, you=you, them=them, question=q)
    v['cards'] = {n: dict(cost=c, type=t, text=x) for n, (c, t, x) in RULES.items()}
    if kind in ('priority', 'attack', 'block'):
        v['worked'] = {}
    return dict(v, **more)


def lands(*ids):
    return [field(i, 'Test Field') for i in ids]


def priority(*cards, ends=('next', 'turn'), **more):
    """A priority question that offers these cards of the hand."""
    offers = []
    for i, c in enumerate(cards):
        kind = 'play' if c['land'] else 'cast'
        cost = {} if c['land'] else dict(cost=RULES[c['name']][0])
        offers.append(choice(f'#{i}', kind, c, **cost))
    offers += [choice(x, x) for x in ends]
    more.setdefault('hand', list(cards))
    return view('priority', offers, **more)


def attack(*cards, **more):
    cs = [choice(f'#{i}', 'attack', c) for i, c in enumerate(cards)]
    more.setdefault('you', dict(battlefield=list(cards)))
    return view('attack', cs, 'ATTACK with', 0, len(cs), phase='COMBAT_DECLARE_ATTACKERS', **more)


def target(*choices, burn=None, mark='  HARMFUL', **more):
    said = [dict(kind='note', text=mark)] if mark else []
    if burn:
        said.append(dict(kind='note', text=f'  BURN {burn}'))
    title = 'TARGET for Shock: Shock deals 2 damage to any target.'
    return view('choose', list(choices), title, said=said, **more)


FOE = choice('#0', 'player', label='Ben')
SELF = choice('#1', 'player', label='Ada')
OGRE = choice('#2', 'card', field(30, 'Test Ogre', False))
BEAR = choice('#3', 'card', field(31, 'Test Bear'))
SHOCK = card(9, 'Shock')


def aimed(**more):
    more.setdefault('them', dict(battlefield=[field(30, 'Test Ogre', False)]))
    more.setdefault('you', dict(battlefield=[field(31, 'Test Bear')]))
    return target(FOE, SELF, OGRE, BEAR, **more)


def keep(hand, bottom=0):
    title = f'KEEP? (on the draw) bottom {bottom} | ' + ''.join(f'{n}, ' for n in hand)
    cards = [card(i + 1, n) for i, n in enumerate(hand)]
    return view('choose', texts('yes', 'no'), title, turn=0, phase='', hand=cards)


class Fake:
    """A model that says these, again from the start when they run out. None fails the test."""

    def __init__(self, *replies):
        self.replies, self.asked = replies, []

    def ask(self, messages, temp):
        self.asked.append((copy.deepcopy(messages), temp))
        said = self.replies[(len(self.asked) - 1) % len(self.replies)]
        if said is None:
            raise AssertionError('the model was asked')
        if isinstance(said, BaseException):
            raise said
        return said


def reply(picks, why='Because Shock.'):
    return json.dumps(dict(reason=why, choice=picks))


def menu_of(message):
    """The numbered lines at the end of the message."""
    last = message.rsplit('\n\n', 1)[1].split('\n')
    return [x.split('. ', 1)[1] for x in last if x.split('. ')[0].isdigit()]


def fits(question, picks):
    """Person.fits in the app, with picks joined as an answer."""
    answer = ';'.join(picks) or 'none'
    if answer == 'none' and question.get('min', 0) == 0:
        return True
    ids = [c['id'] for c in question['choices']]
    if not question.get('min', 0) <= len(picks) <= question.get('max', 0):
        return False
    return len(set(picks)) == len(picks) and set(picks) <= set(ids)


def run(test, *args, **more):
    """coach.py in a process of its own, behind the guard."""
    with mock.patch.object(test_pilot, 'GUARD', GUARD):
        return test_pilot.Pilot(test, *args, **more)


class Holding:
    """A model server that never answers a question, and notices when the asker goes."""

    def __init__(self, test):
        self.asked, self.closed = threading.Event(), threading.Event()
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                found = self.path == '/v1/models'
                self.send_response(200 if found else 404)
                self.end_headers()
                self.wfile.write(json.dumps({'data': [{'id': MODEL}]}).encode())

            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                server.asked.set()
                self.connection.settimeout(WAIT)
                try:
                    if not self.connection.recv(1):
                        server.closed.set()
                except ConnectionError:
                    server.closed.set()

            def log_message(self, *args):
                pass

        httpd = test_pilot.Threaded(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{httpd.server_address[1]}'
        threading.Thread(target=httpd.serve_forever, args=(0.01,), daemon=True).start()
        test.addCleanup(httpd.server_close)
        test.addCleanup(httpd.shutdown)


class Process(test_pilot.Case):
    def ready(self, p):
        """Wait until the program's own code is about to run."""
        end = time.monotonic() + WAIT
        while 'ready\n' not in p.stderr():
            self.assertLess(time.monotonic(), end, p.stderr())
            time.sleep(0.01)

    def said(self, mode, request, **more):
        p = run(self, mode, **more)
        p.send(request)
        self.assertEqual(p.wait(), 0, p.stderr())
        lines = p.all()
        self.assertEqual(len(lines), 1, lines)
        self.assertEqual(p.raw[0].count(b'\n'), 1)
        self.assertNotIn('Traceback', p.stderr())
        return lines[0]

    def ask(self, url, v, model=MODEL, **more):
        return self.said('ask', dict(url=url, model=model, view=v), **more)


class Question(Process):
    def test_reads_like_the_table(self):
        everything = real()
        for name, v, printed in everything:
            with self.subTest(name):
                self.assertEqual(coach.text(v), printed)
                lines = printed.split('\n')
                p = coach.seat(v).parse(coach.text(v))
                offered = [c for c in v['question'].get('choices', []) if c['kind'] != 'tap']
                if v['question']['kind'] == 'priority':
                    offered = [c for c in offered if c['kind'] in ('play', 'cast', 'activate')]
                if p and len(offered) <= 45:
                    self.assertEqual(len(p['opts']), len(offered))
                    for c, option in zip(offered, p['opts']):
                        self.assertIn(f'    {c["id"]} {option}', lines)
                self.assertNotRegex(coach.text(v), r'(?m)^    #\d+ tap ')
        kinds = {v['question']['kind'] for _, v, _ in everything}
        self.assertEqual(kinds, {'priority', 'attack', 'block', 'choose', 'order', 'name'})
        choices = [c for _, v, _ in everything for c in v['question'].get('choices', [])]
        self.assertTrue(any(c['kind'] == 'tap' for c in choices))

    def test_reads_like_the_table_where_no_saved_view_does(self):
        walker = dict(id=40, name='Test Walker', zone='Battlefield', planeswalker=True, loyalty=4)
        counters = {'P1P1': 2, 'X': 1}
        hurt = field(41, 'Test Bear', damage=1, tapped=True, sick=True, counters=counters)
        v = view(
            'block',
            [choice('#0', 'block', hurt, other=42, needs=2)],
            'BLOCKS',
            0,
            1,
            yourTurn=False,
            pool=dict(R=2, G=1),
            you=dict(battlefield=[hurt, walker], graveyard=[card(1, 'Shock'), card(2, 'Shock')]),
            them=dict(
                battlefield=[
                    field(42, 'Test Ogre', False),
                    field(43, 'Test Field', False, chosenType='Elf', tapped=True),
                    field(44, '', False, creature=True, power=2, toughness=2, faceDown=True),
                ]
            ),
            combat=[
                dict(attacker=42, attacked=40),
                dict(attacker=44),
                dict(attacker=42, attacked=-1),
            ],
            stack=[dict(name='Shock', by='Ben', text='Shock deals 2 damage.')],
            said=[
                dict(kind='log', text='Damage: something'),
                dict(kind='error', text='engine could not play Shock (1)'),
                dict(kind='revealed', zone='Hand', cards=[dict(id=5, name='Shock'), dict(id=1000006)]),
                dict(kind='revealed', zone='Library', of=40, cards=[dict(name='Shock')]),
                dict(kind='revealed', zone='Hand'),
            ],
        )
        bear = 'Test Bear 2/2 (dmg 1) [mine,tapped,sick,[P1P1 x 2, X]] id41'
        ogre = 'Test Ogre 2/2 [theirs] id42'
        self.assertEqual(
            coach.text(v),
            '  | Damage: something\n'
            '!! engine could not play Shock (1)\n'
            '  REVEALED (their Hand): [Shock (5), Face-down card (H6)]\n'
            '  REVEALED (their Library, 1 of 40): Shock\n'
            '  REVEALED (their Hand, 0 of 0): \n'
            '== Turn 3 (THEIRS) MAIN1 | me 20 life, lib 50 | them 20 life, hand 3 | pool 3\n'
            f'  THEIRS {{Test Field<Elf>(T)=1}} | {ogre} |  2/2 [theirs] id44\n'
            f'  MINE {{}} | {bear} | Test Walker loyalty 4 [theirs] id40\n'
            '  MY GY {Shock=2}\n'
            '  THEIR GY {}\n'
            '  MY HAND: \n'
            '  STACK: Shock by Ben - Shock deals 2 damage.\n'
            f'  ATTACKERS: [{ogre} -> Test Walker (40),  2/2 [theirs] id44 -> Ada,'
            f' {ogre} -> <Nothing>]\n'
            '? BLOCKS  [choose 0..1]\n'
            f'    #0 {bear} blocks {ogre} (needs 2 blockers)\n',
        )
        many = view('choose', texts(*map(str, range(46))), 'NUMBER', turn=0)
        said = '? NUMBER  [choose 1]\n    (46 options; type the name)\n'
        self.assertEqual(coach.text(many), said)
        # and the coach still has each of them on its menu
        self.assertEqual(coach.messages(many)[1], [f'#{i}' for i in range(46)])
        most = view('choose', texts(*map(str, range(45))), 'NUMBER', turn=0)
        self.assertEqual(coach.text(most).split('\n')[1:-1], [f'    #{i} {i}' for i in range(45)])
        # a rules text of two lines is one line, as the table has it
        two = priority(card(1, 'Test Bear'))
        two['cards']['Test Bear']['text'] = 'Grow.\nThen rest.'
        self.assertIn('| Grow.\\nThen rest.', coach.messages(two)[0][1]['content'])

    def test_a_revealed_face_down_card(self):
        # nameless, and with a name that another card gave it
        down = [dict(id=5, name='Shock'), dict(id=1000001), dict(id=1000002, name='Test Bear')]
        v = priority(said=[dict(kind='revealed', zone='Hand', cards=down)])
        line = '  REVEALED (their Hand): [Shock (5), Face-down card (H1), Test Bear (H2)]'
        self.assertEqual(coach.text(v).split('\n')[0], line)

    def test_only_the_view_is_told(self):
        face_down = field(50, '', False, creature=True, power=2, toughness=2, faceDown=True)
        v = priority(
            card(1, 'Test Bear'),
            them=dict(
                handSize=4,
                battlefield=[face_down, field(51, 'Test Ogre', False)],
                graveyard=[card(52, 'Test Wall', 'Graveyard', False)],
                exile=[card(53, 'Exiled Secret', 'Exile', False)],
            ),
            you=dict(battlefield=lands(2, 3)),
            stack=[dict(name='Shock', by='Ben', text='Shock deals 2 damage.')],
            said=[dict(kind='revealed', zone='Hand', cards=[dict(id=5, name='Test Blaze')])],
        )
        for name in ('Exiled Secret', 'Unseen Card'):
            v['cards'][name] = dict(cost='{U}', type='Instant', text=f'{name} rules.')
        first = coach.messages(v)
        told = ' '.join(x['content'] for x in first[0])
        for name in ('Test Bear', 'Test Field', 'Test Ogre', 'Test Wall', 'Shock', 'Test Blaze'):
            self.assertIn(name, told)
        for name in ('Exiled Secret', 'Unseen Card', 'Your deck', 'Your plan'):
            self.assertNotIn(name, told)
        self.assertIn('opponent 20 life, hand 4', told)
        self.assertEqual([x['role'] for x in first[0]], ['system', 'user'])
        self.assertEqual(
            first[0][0]['content'],
            play.SYSTEM.split('Reply with only this JSON:')[0] + coach._COACH,
        )
        self.assertNotIn('"plan"', first[0][0]['content'])
        # nothing is kept from one question to the next
        other = priority(card(1, 'Test Blaze'), said=[dict(kind='log', text='Unseen Card died')])
        coach.messages(other)
        self.assertEqual(coach.messages(v), first)
        # whose cards are whose: the person's own are not listed as the opponent's
        mine = told.split('Rules text of your cards')[1].split('Rules text of cards your')[0]
        self.assertIn('Test Bear |', mine)
        self.assertNotIn('Test Ogre |', mine)
        theirs = told.split('Rules text of cards your opponent has shown')[1]
        self.assertIn('Test Ogre |', theirs)

    def test_the_persons_own_cards_are_listed_as_theirs(self):
        # the same name on both sides: it is the person's card and one the opponent has shown
        both = dict(battlefield=[field(60, 'Test Bear', False)])
        for zone in ('graveyard', 'exile', 'command'):
            with self.subTest(zone):
                v = priority(them=both, you={zone: [card(61, 'Test Bear', zone)]})
                own = coach.seat(v).deck
                self.assertEqual(own, ['Test Bear'])
        v = priority(them=both, stack=[dict(name='Test Bear', by='Ada', text='x')])
        self.assertEqual(coach.seat(v).deck, ['Test Bear'])
        v = priority(them=both, stack=[dict(name='Test Bear', by='Ben', text='x')])
        self.assertEqual(coach.seat(v).deck, [])
        v = view('choose', [choice('#0', 'card', card(62, 'Shock', 'Library'))], 'SCRY')
        self.assertEqual(coach.seat(v).deck, ['Shock'])
        v['question']['choices'][0]['card']['mine'] = False
        self.assertEqual(coach.seat(v).deck, [])

    def test_a_choose_question_has_the_board_too(self):
        v = aimed()
        self.assertNotIn('== Turn', coach.text(v))
        asked = coach.messages(v)[0][1]['content']
        board = asked.split('Board:\n')[1].split('\n\n')[0]
        self.assertTrue(board.startswith('== Turn 3 (YOUR TURN) MAIN1 | you 20 life'), board)
        self.assertIn('Test Ogre 2/2', board)
        self.assertNotIn('HARMFUL', board)
        # before the game has begun there is no board
        start = coach.messages(keep(['Test Field'] * 3 + ['Test Bear'] * 3 + ['Shock']))[0]
        self.assertNotIn('== Turn', start[1]['content'])

    def test_never_talks_to_a_table(self):
        for name, v in with_choices():
            with self.subTest(name), self.assertRaises(RuntimeError):
                coach.seat(v).send('view')
        for command in (('facts',), ('card Shock',), ()):
            with self.assertRaises(RuntimeError):
                coach.seat(priority()).send(*command)
        server = test_pilot.Server(self, replies=[reply([1])])
        connects = os.path.join(self.home, 'connects')
        views = priority(card(1, 'Test Bear'), SHOCK), attack(field(3, 'Test Bear'))
        for v in (aimed(), *views):
            p = run(self, 'ask', env=dict(CONNECTS=connects))
            p.send(dict(url=server.url, model=MODEL, view=v))
            self.assertIn('picks', p.line(), p.stderr())
            self.assertEqual(p.wait(), 0)
        with open(connects) as f:
            self.assertEqual(set(f.read().split('\n')) - {''}, {f'127.0.0.1 {server.port}'})

    def test_every_line_has_its_choice(self):
        seen = 0
        for name, v in with_choices():
            with self.subTest(name):
                msgs, ids = coach.messages(v)
                lines = menu_of(msgs[1]['content'])
                self.assertEqual(len(lines), len(ids))
                self.assertEqual(len(set(ids)), len(ids))
                by = {c['id']: c for c in v['question']['choices']}
                self.assertLessEqual(set(ids), set(by))
                for line, i in zip(lines, ids):
                    c = by[i]
                    if c.get('card', {}).get('name'):
                        self.assertIn(c['card']['name'], line)
                        if c['kind'] in ('card', 'attack', 'block'):
                            self.assertIn(f'id{c["card"]["id"]}', line)
                    seen += 1
        self.assertGreater(seen, 100)
        two = priority(card(1, 'Test Field'), card(2, 'Test Field'))
        msgs, ids = coach.messages(two)
        self.assertEqual((menu_of(msgs[1]['content']), ids), (['play Test Field'], ['#0']))
        # the winning one of two alike is the one behind the line
        two = priority(card(1, 'Shock'), card(2, 'Shock'), worked=dict(win='#1'))
        self.assertEqual(coach.messages(two)[1], ['#1'])
        two = priority(card(1, 'Test Bear'))
        ability = two['question']['choices'][0]
        ability.update(kind='activate', cost='{G}', text='Grow.')
        two['question']['choices'].insert(1, dict(ability, id='#9'))
        self.assertEqual(coach.messages(two)[1], ['#0', 'next'])
        two['worked'] = dict(win='#9')
        self.assertEqual(coach.messages(two)[1], ['#9'])  # and only it, as it wins
        # the lines stay in the table's order, also where the guardrails let a winning spell be
        both = dict(win='#1', lethal=[3])
        v = priority(SHOCK, card(2, 'Test Bear'), ends=('pass',), phase='COMBAT_BEGIN', worked=both)
        self.assertEqual(coach.messages(v)[1], ['#0', '#1', 'pass'])
        # a card's text of two lines is one line of a menu
        two = priority(card(1, 'Test Bear'))
        two['question']['choices'][0].update(kind='activate', cost='{G}', text='Grow.\nThen rest.')
        self.assertEqual(coach.messages(two)[1], ['#0', 'next'])


# the guardrails of section 4: a view in which each takes a move off, and the ids it takes
def guarded():
    seven = ['Test Field'] * 3 + ['Test Bear'] * 3 + ['Shock']
    dry = ['Test Bear'] * 6 + ['Shock']
    bear, wall = field(3, 'Test Bear'), field(4, 'Test Wall', power=0, toughness=3)
    big = field(5, 'Test Ogre')
    walker = dict(
        id=40, name='Test Walker', zone='Battlefield', mine=False, planeswalker=True, loyalty=4
    )
    lethal = attack(
        bear, big, worked=dict(lethal=[3, 5], facts=['WINS']), them=dict(battlefield=[walker])
    )
    lethal['question']['choices'].append(choice('#2', 'attack', bear, other=40))
    spell = priority(card(1, 'Test Bear'), SHOCK, worked=dict(win='#1'))
    xs = view(
        'choose',
        texts('0', '1', '2', '3'),
        'X for Test Blaze',
        hand=[card(9, 'Test Blaze')],
        you=dict(battlefield=lands(1, 2, 3)),
    )
    return dict(
        keeps_a_good_hand=(keep(seven), ['#1']),
        mulligans_a_bad_one=(keep(dry), ['#0']),
        goes_to_combat_to_win=(
            priority(card(1, 'Test Field'), SHOCK, worked=dict(lethal=[3])),
            ['#0', '#1', 'turn'],
        ),
        attacks_with_all_to_win=(lethal, ['#2']),
        # id13 is not one of the winners, though its number ends in 3
        attacks_with_the_winners=(
            attack(bear, field(13, 'Test Ogre'), worked=dict(lethal=[3])),
            ['#1'],
        ),
        uses_a_winning_spell=(spell, ['#0', 'next', 'turn']),
        aims_to_win=(aimed(burn='2 0 2'), ['#1', '#2', '#3']),
        land_first=(priority(card(1, 'Test Field'), card(2, 'Test Bear')), ['#1', 'next', 'turn']),
        combat_before_the_end=(priority(card(2, 'Test Bear')), ['turn']),
        no_attack_with_0_power=(attack(bear, wall), ['#1']),
        no_x_spell_for_0=(
            priority(card(1, 'Test Blaze'), card(2, 'Test Bear'), you=dict(battlefield=lands(7))),
            ['#0', 'turn'],  # ending the turn is the other rule
        ),
        no_x_of_0=(xs, ['#0', '#3']),
        hurts_theirs=(aimed(), ['#1', '#3']),
        helps_yours=(aimed(mark='  HELPFUL'), ['#0', '#2']),
    )


class Help(unittest.TestCase):
    def test_combat_math_is_told(self):
        facts = ['Their creatures can hit back for 3.', 'Attacking with everything deals 2.']
        asked = coach.messages(priority(card(1, 'Test Bear'), worked=dict(facts=facts)))[0][1]
        parts = asked['content'].split('\n\n')
        at = parts.index('\n'.join([HEADING, *facts]))
        self.assertTrue(parts[at - 1].startswith('Board:\n'))
        self.assertTrue(parts[at + 1].startswith('What do you do now?'))
        blocker = field(3, 'Test Bear')
        block = view(
            'block',
            [choice('#0', 'block', blocker, other=30)],
            'BLOCKS',
            0,
            1,
            you=dict(battlefield=[blocker]),
            them=dict(battlefield=[field(30, 'Test Ogre', False)]),
            combat=[dict(attacker=30)],
        )
        for v in (priority(card(1, 'Test Bear')), attack(field(3, 'Test Bear')), block):
            with self.subTest(v['question']['kind']):
                self.assertNotIn('problem', coach.advise(Fake(reply([1])), v))
                for worked in (None, dict(failed=True)):
                    v['worked'] = worked
                    self.assertEqual(coach.advise(Fake(None), v), NO_MATH)
                    self.assertIsNone(coach.alone(v))
                del v['worked']
                self.assertEqual(coach.advise(Fake(None), v), NO_MATH)
        self.assertNotIn('worked', aimed())
        self.assertIn('picks', coach.advise(Fake(reply([1])), aimed()))

    def test_same_menu_as_a_pilot(self):
        compared = 0
        for x in saved('coach_views.json')['views']:
            v = x['view']
            if coach._problem(v):
                continue
            with self.subTest(x['game'], line=v.get('line')):
                _, _, m, _ = coach._question(v)
                pilot = [label for label, _ in pilot_menu(x)]
                # a pilot drops a refused spell by its command, after the guardrails (AC-8)
                for said in v.get('said', []):
                    hit = re.match(r'engine could not play (.+?) \(\d+\)', said.get('text', ''))
                    if hit and v['question']['kind'] == 'priority':
                        pilot = [a for a in pilot if not a.startswith(f'cast {hit[1]} ')]
                self.assertEqual(pilot, [a for a, _ in m])
                compared += 1
        self.assertGreater(compared, 35)

    def test_never_suggests_what_guardrails_remove(self):
        for name, (v, gone) in guarded().items():
            with self.subTest(name):
                offered = [c['id'] for c in v['question']['choices']]
                self.assertLessEqual(set(gone), set(offered))
                msgs, ids = coach.messages(v)
                self.assertEqual(ids, [i for i in offered if i not in gone])
                self.assertEqual(len(menu_of(msgs[1]['content'])), len(ids))
                for n in range(len(offered) + 3):
                    advice = coach.advise(Fake(reply([n])), v)
                    self.assertFalse(set(advice.get('picks', [])) & set(gone), (n, advice))

    def test_works_without_the_burn_line(self):
        # the table leaves it out when the damage depends on something that the person may not see
        v = aimed(burn=None, them=dict(life=2, battlefield=[field(30, 'Test Ogre', False)]))
        self.assertIsNone(coach.alone(v))
        self.assertEqual(coach.messages(v)[1], ['#0', '#2'])
        advice = coach.advise(Fake(reply([1])), v)
        self.assertEqual(advice, dict(picks=['#0'], why='Because Shock.'))
        # one creature of theirs is all there is to hurt: no claim that it wins
        v = target(SELF, OGRE, them=dict(life=2, battlefield=[field(30, 'Test Ogre', False)]))
        self.assertEqual(coach.advise(Fake(None), v), dict(picks=['#2'], why=OTHERS))

    def test_a_refused_spell_is_not_suggested_next(self):
        refused = [dict(kind='error', text='engine could not play Shock (36)')]
        v = priority(card(36, 'Shock'), card(37, 'Shock'), card(2, 'Test Bear'), said=refused)
        msgs, ids = coach.messages(v)
        self.assertEqual(ids, ['#1', '#2', 'next'])
        self.assertEqual(menu_of(msgs[1]['content'])[0], 'cast Shock {{R}}')
        dropped = [dict(kind='error', text=refused[0]['text'] + ' (dropping queued: [turn])')]
        v = priority(card(36, 'Shock'), card(2, 'Test Bear'), said=dropped)
        self.assertEqual(coach.messages(v)[1], ['#1', 'next'])
        # a refused spell that would win is not suggested, and nothing says that it wins
        v = priority(card(36, 'Shock'), card(2, 'Test Bear'), said=refused, worked=dict(win='#0'))
        self.assertEqual(coach.messages(v)[1], ['#1', 'next'])
        # nothing else is left, so it stays
        v = priority(card(36, 'Shock'), ends=(), said=refused)
        self.assertEqual(coach.messages(v)[1], ['#0'])
        # only the table says so, and only of spells: a target stays
        v = priority(card(36, 'Shock'), said=[dict(kind='log', text=refused[0]['text'])])
        self.assertIn('#0', coach.messages(v)[1])
        v = target(FOE, choice('#1', 'card', field(36, 'Test Ogre', False)), mark='')
        v['said'] = refused
        self.assertEqual(coach.messages(v)[1], ['#0', '#1'])

    def test_passes_over_an_own_spell(self):
        stack = [dict(name='Test Bear', by='Ada', text='Test Bear')]
        own = dict(ends=('pass',), stack=stack, pool=dict(R=1))
        nothing = priority(**own)
        self.assertEqual(coach.alone(nothing), dict(picks=['pass'], why=OTHERS))
        for cards, ids in (
            ([SHOCK], ['#0', 'pass']),
            ([SHOCK, card(2, 'Test Bear')], ['#0', '#1', 'pass']),
        ):
            with self.subTest(len(cards)):
                v = priority(*cards, **own)
                self.assertIsNone(coach.alone(v))
                msgs, got = coach.messages(v)
                self.assertEqual(got, ids)
                self.assertEqual(menu_of(msgs[1]['content'])[-1], 'do not respond, let it resolve')
                advice = coach.advise(Fake(reply([len(ids)])), v)
                self.assertEqual(advice['picks'], ['pass'])
        # against their spell the table offers ok, and that is what the line stands for
        v = priority(SHOCK, ends=('pass', 'ok'), stack=stack)
        self.assertEqual(coach.messages(v)[1], ['#0', 'ok'])
        counts = set()
        for name, v, _ in real():
            q = v['question']
            kinds = [c['kind'] for c in q.get('choices', [])]
            if q['kind'] == 'priority' and v.get('stack') and 'pass' in kinds and 'ok' not in kinds:
                with self.subTest(name):
                    msgs, ids = coach.messages(v)
                    self.assertEqual(ids[-1], 'pass')
                    counts.add(min(len(ids) - 1, 2))
        self.assertEqual(counts, {0, 1, 2})

    def test_never_fewer_than_the_question_takes(self):
        both = 'TARGET for Shock: Shock deals 2 damage to each of two targets.'
        for choices, ids in (
            ([SELF, FOE], ['#1', '#0']),
            ([FOE, SELF], ['#0', '#1']),
            # their side is enough, so the own player stays off
            ([SELF, FOE, OGRE], ['#0', '#2']),
            ([SELF, FOE, OGRE, BEAR], ['#0', '#2']),
        ):
            with self.subTest(len(choices), first=choices[0]['label']):
                v = aimed(burn='2 0 1')
                v['question'].update(title=both, min=2, max=2, choices=copy.deepcopy(choices))
                self.assertEqual(coach.messages(v)[1], ids)
                advice = coach.advise(Fake(reply([1, 2])), v)
                self.assertTrue(fits(v['question'], advice['picks']), advice)
                # no claim that it wins, as no move was taken off
                self.assertNotEqual(advice['why'], WINS)
        # a title of two lines: how many it takes comes from the question, not from the line
        v = view('choose', texts('a', 'b', 'c'), 'PICK for Test: Two.\nThen rest.', 2, 2)
        self.assertEqual(coach.advise(Fake(reply([1]), reply([1, 3])), v)['picks'], ['#0', '#2'])
        self.assertIn('Choose exactly 2.', coach.messages(v)[0][1]['content'])
        # fewer choices than it takes
        v = view('choose', texts('a'), 'PICK', 2, 2)
        self.assertEqual(coach.advise(Fake(None), v), NOTHING)
        self.assertIsNone(coach.alone(v))
        # and over every saved view, whatever the model says
        replies = [reply([]), reply([0]), reply([1, 1]), reply([2, 1]), 'no idea']
        replies += [reply(list(range(1, n + 1))) for n in range(1, 13)]
        checked = 0
        for name, v in with_choices():
            for said in replies:
                advice = coach.advise(Fake(said), v)
                if 'picks' in advice:
                    self.assertTrue(fits(v['question'], advice['picks']), (name, said, advice))
                    checked += 1
        self.assertGreater(checked, 300)

    def test_one_move_left(self):
        land, field_ = 'Test Field', ['Test Field']
        keeps = 'The number of lands is right, and their colors fit.'
        small = 'It has a land, and another mulligan would cost more.'
        back = 'It has too few or too many lands, or they cannot pay for the cheap cards.'
        seven = field_ * 3 + ['Test Bear'] * 4
        rows = guarded()
        expected = [
            (keep(seven), ['#0'], keeps),
            (keep(seven, bottom=1), ['#0'], keeps),  # 6 cards
            (keep(seven, bottom=2), ['#0'], small),  # 5 cards
            (keep(field_ + ['Test Bear'] * 4), ['#0'], small),
            (keep(['Test Bear'] * 7), ['#1'], back),
            (rows['goes_to_combat_to_win'][0], ['next'], ATTACK_WINS),
            (rows['attacks_with_all_to_win'][0], ['#0', '#1'], ATTACK_WINS),
            (rows['uses_a_winning_spell'][0], ['#1'], WINS),
            (rows['aims_to_win'][0], ['#0'], WINS),
            (priority(card(1, land), card(2, 'Test Bear')), ['#0'], LAND),
            (priority(ends=('next', 'turn')), ['next'], OTHERS),
            (priority(card(2, 'Test Bear'), ends=(), worked=dict(win='#7')), ['#0'], OTHERS),
            (priority(ends=('pass', 'next'), yourTurn=False), ['pass'], OTHERS),
            (target(SELF, OGRE, burn='2 0 20'), ['#2'], OTHERS),
            (view('choose', texts('a', 'b'), 'BOTH', 2, 2), ['#0', '#1'], OTHERS),
        ]
        for v, picks, why in expected:
            with self.subTest(why, picks=picks, title=v['question']['title']):
                self.assertEqual(coach.alone(v), dict(picks=picks, why=why))
                self.assertEqual(coach.advise(Fake(None), v), dict(picks=picks, why=why))
        # no win is claimed for any other move, whatever the table worked out
        stack = [dict(name='Shock', by='Ben', text='x')]
        refused = [dict(kind='error', text='engine could not play Shock (9)')]
        for v, picks, why in (
            (priority(ends=('ok',), stack=stack, worked=dict(lethal=[3])), ['ok'], OTHERS),
            (target(FOE, burn='2 0 20'), ['#0'], OTHERS),
            (target(FOE, mark=''), ['#0'], OTHERS),
            (target(SELF, OGRE, burn='2 0 2'), ['#2'], OTHERS),
            (target(FOE, burn='2 0 3'), ['#0'], OTHERS),  # one short
            (priority(card(1, land), SHOCK, worked=dict(win='#1'), said=refused), ['#0'], LAND),
            # with the sure attack it wins
            (aimed(burn='2 3 5'), ['#0'], WINS),
        ):
            with self.subTest(why, picks=picks, said=v['said'] if 'said' in v else None):
                self.assertEqual(coach.alone(v), dict(picks=picks, why=why))
        order = view('order', texts('one', 'two'), 'ORDER your triggers', 2, 2)
        self.assertIsNone(coach.alone(order))
        self.assertEqual(coach.advise(Fake(reply([2, 1])), order)['picks'], ['#1', '#0'])
        # several moves are left
        self.assertIsNone(coach.alone(priority(card(2, 'Test Bear'), SHOCK, ends=())))
        self.assertIsNone(coach.alone(aimed()))
        self.assertIsNone(coach.alone(attack(field(3, 'Test Bear'))))
        # no attack is claimed to win where the ids of the winners are on no line
        v = attack(field(3, 'Test Bear'), worked=dict(lethal=[99]))
        v['question']['choices'].append(choice('#1', 'attack', field(3, 'Test Bear'), other=40))
        v['them']['battlefield'] = [dict(id=40, name='Test Walker', planeswalker=True)]
        self.assertIsNone(coach.alone(v))

    def test_marks_of_another_question(self):
        # The table picks an only target without asking, and its marks stay in `said`.
        def mark(text, kind='note'):
            return dict(kind=kind, text=text)

        def logged(who, line):
            return mark(f'Add To Stack: {who} {line}', 'log')

        harm, help_, burn = mark('  HARMFUL'), mark('  HELPFUL'), mark('  BURN 2 0 2')
        twice = 'Destroy target creature. Target creature gains flying.'
        for name, said, rules in (
            ('two kinds', [harm, help_], None),
            ('the same kind twice', [harm, harm], None),
            ('an old BURN', [harm, burn, harm], None),
            ('two BURN lines', [burn, harm, burn], None),
            ('one old mark, of an earlier part of this spell', [harm], twice),
            ('one line of three asks twice', [harm], f'Flying\\n{twice}\\nVigilance'),
            ('any target after another', [harm], 'Target creature deals damage to any target.'),
            ('any target and two more', [harm], f'Deals damage to any target. {twice}'),
            ('two modes of a Spree card', [harm], SPREE),
            ('two lines, of which two may be chosen', [harm], modes('one or more')),
            ('two lines, of which two are chosen', [harm], modes('two')),
            ('two lines, of which both may be chosen', [harm], modes('one or both')),
            ('three lines, of which three are chosen', [harm], modes('three')),
            ('two lines, of which up to two are chosen', [harm], modes('up to two')),
            ('two lines that can be joined', [harm], 'Entwine {2}\\n' + modes('one')),
            ('two lines that can be paid for', [harm], 'Escalate {2}\\n' + modes('one')),
        ):
            with self.subTest(name):
                v = target(FOE, SELF, OGRE, BEAR, mark='')
                v['said'] = said
                if rules:
                    v['cards']['Shock']['text'] = rules
                self.assertEqual(coach.messages(v)[1], ['#0', '#1', '#2', '#3'])
                self.assertIsNone(coach.alone(v))
                advice = coach.advise(Fake(reply([4])), v)
                self.assertEqual(advice['picks'], ['#3'])
        # with these, the mark is of the question that is open
        for name, said, rules in (
            ('nothing else', [harm], None),
            ('their ability', [harm, logged('Ben', 'cast Shock targeting [Ada]')], None),
            ('an own spell before', [harm, logged('Ada', 'cast Shock targeting [Ada]')], None),
            ('one of two lines is chosen', [harm], modes('one')),
            # an emblem has no card in the view
            ('a source that is not known', [harm], ''),
            ('reminder text', [harm], 'Destroy target creature. (A target is chosen.)'),
        ):
            with self.subTest(name):
                v = target(FOE, SELF, mark='')
                v['said'] = said
                if rules:
                    v['cards']['Shock']['text'] = rules
                elif rules == '':
                    del v['cards']['Shock']
                self.assertEqual(coach.alone(v), dict(picks=['#0'], why=OTHERS))

    def test_a_card_that_says_target_in_several_places(self):
        def marked(name, rules, choices, *said, **more):
            v = view('choose', list(choices), f'TARGET for {name}: ', said=list(said), **more)
            if rules is not None:
                v['cards'][name] = dict(cost='', type='', text=rules)
            return v

        def note(text):
            return dict(kind='note', text=text)

        # an ability and a line that only mentions targets
        terror = (
            'Flying\\nSpells your opponents cast that target Terror of the Peaks cost an additional'
            " 3 life to cast.\\nWhenever another creature you control enters, Terror of the Peaks"
            " deals damage equal to that creature's power to any target."
        )
        burn = [note('  HARMFUL'), note('  BURN 5 0 5')]
        v = marked('Terror of the Peaks', terror, [SELF, FOE, OGRE], *burn)
        with self.subTest('a line that mentions targets'):
            self.assertEqual(coach.alone(v), dict(picks=['#0'], why=WINS))
        # the table never picks "any target" by itself, as both players are one
        dragon = (
            'Flying\\nWhenever Drakuseth, Maw of Flames attacks, it deals 4 damage to any target'
            ' and 3 damage to each of up to two other targets.'
        )
        burn = [note('  HARMFUL'), note('  BURN 4 0 2')]
        for name, source, rules in (
            ('any target first in its line', 'Drakuseth, Maw of Flames', dragon),
            ('an emblem', 'Emblem — Chandra, Torch of Defiance', None),
        ):
            v = marked(source, rules, [SELF, FOE, OGRE], *burn)
            with self.subTest(name):
                self.assertEqual(coach.alone(v), dict(picks=['#0'], why=WINS))
        saga = (
            '\\nI — Create a token.\\nII — Put a +1/+1 counter on target creature you control.'
            '\\nIII — Target creature you control gains double strike until end of turn.'
        )
        v = marked('Test Saga', saga, [OGRE, BEAR], note('  HELPFUL'))
        with self.subTest('one target in each line'):
            self.assertEqual(coach.alone(v), dict(picks=['#3'], why=OTHERS))
        # the aura that made the trigger was cast on an own creature just before
        aura = 'Add To Stack: Ada cast Ethereal Armor targeting [Test Bear (31)]'
        v = marked(
            'Optimistic Scavenger',
            'Eerie — Whenever an enchantment enters, put a +1/+1 counter on target creature.',
            [OGRE, BEAR],
            note('  HELPFUL'),
            dict(kind='log', text=aura),
        )
        with self.subTest('an own spell before'):
            self.assertEqual(coach.alone(v), dict(picks=['#3'], why=OTHERS))

    def test_the_persons_options_stay(self):
        for name, (v, gone) in guarded().items():
            with self.subTest(name):
                before = copy.deepcopy(v)
                advice = coach.advise(Fake(reply([1], 'Good.')), v)
                self.assertEqual(v, before)
                self.assertEqual(set(advice), {'picks', 'why'})
                coach.messages(v)
                self.assertEqual(v, before)


SPREE = 'Spree \\n+ {1}{U} — Counter target spell.\\n+ {3} — Copy target creature.'


def modes(how_many):
    return f'Choose {how_many} —\\n• Counter target spell.\\n• Destroy target creature.'


def _one_line(rules):
    return rules.replace('\n', '\\n')


def pilot_menu(x):
    """The menu that a play.Seat with help makes of the lines that the table printed."""
    v, deck = x['view'], x['deck']
    worked = v.get('worked', {})
    with open(os.path.join(ROOT, 'decks', deck + '.txt'), encoding='utf-8') as f:
        lines = [x.strip().split(' ', 1) for x in f]
    deck = [(int(x[0]), x[1]) for x in lines if len(x) == 2 and x[0].isdigit()]
    cards = {
        n: ' | '.join([n, i.get('cost', ''), i.get('type', ''), _one_line(i.get('text', ''))])
        for n, i in v.get('cards', {}).items()
    }

    def table(command):
        if command == 'facts':
            said = [f'  FACT {x}' for x in worked.get('facts', [])]
            if worked.get('lethal'):
                said.append('  LETHAL ' + ' '.join(f'id{i}' for i in worked['lethal']))
            if worked.get('win'):
                line = f'(?m)^    {worked["win"]} (.*)$'
                said.append('  WINCAST ' + re.search(line, x['printed'])[1])
            return '\n'.join(said)
        return cards.get(command.removeprefix('card '), '')

    s = play.Seat(0, '', v['you']['name'], True, False)
    s.send = table
    s.deck = [n for _, n in deck]
    s.count = {n: k for k, n in deck}
    s.cards = dict(cards)
    if x.get('board'):
        s.parse(x['board'])
        s.notice()
    p = s.parse(x['printed'])
    s.notice()
    s.study(p)
    return s.guard(p, s.menu(p))


class Answer(Process):
    def test_picks_are_ids(self):
        order = view('order', texts('one', 'two', 'three'), 'ORDER your triggers', 3, 3)
        several = view('choose', texts('a', 'b', 'c'), 'PICK', 0, 2)
        attackers = attack(field(3, 'Test Bear'), field(4, 'Test Ogre'))
        for v, numbers, picks in (
            (aimed(), [2], ['#2']),
            (several, [3, 1], ['#2', '#0']),
            (several, [], []),
            (several, [0], []),
            (several, [2, 2], ['#1']),
            (order, [3, 1, 2], ['#2', '#0', '#1']),
            (attackers, [2, 1], ['#1', '#0']),
            (priority(card(1, 'Test Bear'), card(2, 'Shock')), [3], ['next']),
        ):
            with self.subTest(numbers=numbers, title=v['question']['title']):
                advice = coach.advise(Fake(reply(numbers)), v)
                self.assertEqual(advice, dict(picks=picks, why='Because Shock.'))
                self.assertTrue(fits(v['question'], advice['picks']))

    def test_asks_once_more(self):
        several = view('choose', texts('a', 'b', 'c'), 'PICK', 1, 2)
        limits = [0]
        if hasattr(sys, 'get_int_max_str_digits'):
            self.addCleanup(sys.set_int_max_str_digits, sys.get_int_max_str_digits())
            limits.append(4300)
        for limit in limits:
            if hasattr(sys, 'set_int_max_str_digits'):
                sys.set_int_max_str_digits(limit)
            for bad, reason in (
                (reply([4]), '[4] is not on the menu.'),
                (reply([1, 2, 3]), 'You chose 3 options'),
                ('I would pick the first.', 'No JSON answer found.'),
                ('', 'No JSON answer found.'),
                ('{"choice": [1e999]}', 'No JSON answer found.'),
                # later releases of Python stop int() at so many digits, and earlier ones do not
                ('choice: ' + '9' * 5000, 'found.' if limit else 'menu'),
            ):
                with self.subTest(bad[:40]):
                    model = Fake(bad, reply([2]))
                    self.assertEqual(coach.advise(model, several)['picks'], ['#1'])
                    (first, temp), (second, again) = model.asked
                    self.assertEqual((temp, again), (0.3, 0.3))
                    self.assertEqual(second[:2], first)
                    said = dict(role='assistant', content=bad[-500:] or '(empty)')
                    self.assertEqual(second[2], said)
                    self.assertIn(reason, second[3]['content'])
                    asked = second[3]['content']
                    self.assertTrue(asked.endswith(' Reply again with only the JSON.'))
                    model = Fake(bad)
                    self.assertEqual(coach.advise(model, several), NO_ANSWER)
                    self.assertEqual(len(model.asked), 2)
        # the combat rules that a pilot is told of hold here too
        two = [field(3, 'Test Bear'), field(4, 'Test Bear')]
        block = view(
            'block',
            [choice(f'#{i}', 'block', c, other=30, needs=2) for i, c in enumerate(two)],
            'BLOCKS',
            0,
            2,
            you=dict(battlefield=two),
            them=dict(battlefield=[field(30, 'Test Ogre', False)]),
            combat=[dict(attacker=30)],
        )
        self.assertEqual(coach.advise(Fake(reply([1])), block), NO_ANSWER)

    def test_reason_is_plain_text(self):
        hidden = '\x00\x1b\x7f\x85\n\r\t\u2028\u2029\ud800'
        hidden += '\u200e\u200f\u061c\u202a\u202e\u2066\u2069'  # they turn the text around
        for said, why in (
            ('Use\n\nShock' + hidden + 'now.', 'Use Shock now.'),
            ('\u202eevil\u202c', 'evil'),
            ('x' * 299 + ' yz', 'x' * 299),
            ('ab ' * 200, ('ab ' * 100).strip()),
            (7, '7'),
            (None, ''),
            ('Größe 🐻', 'Größe 🐻'),
        ):
            with self.subTest(said=said):
                advice = coach.advise(Fake(reply([1], said)), aimed())
                self.assertEqual(advice['why'], why)
        lost = play.Lost('gone\nfor\x01good\u202e' + 'x' * 400)
        self.assertEqual(
            coach.advise(Fake(lost), aimed()), {'problem': ('gone for good ' + 'x' * 400)[:300]}
        )

    def test_unreadable_and_empty_views(self):
        for v in (
            dict(error='java.lang.NullPointerException at Test Bear'),
            {},
            dict(question=None),
            view('choose', [], 'NOTHING'),
            view('name', [], 'NAME a card'),
            view('name', texts('Shock'), 'NAME a card'),
            priority(ends=()),
        ):
            with self.subTest(v=str(v.get('question'))):
                self.assertEqual(coach.advise(Fake(None), v), NOTHING)
                self.assertIsNone(coach.alone(v) if v.get('question') else None)
        broken = aimed()
        del broken['you']
        secret = aimed()
        secret['question']['choices'][0]['kind'] = 'Secret Card'
        for v in (
            5,
            [],
            None,
            broken,
            secret,
            view('surprise', texts('a'), 'x'),
            priority(card(1, 'Test Bear'), said=[dict(kind='Secret Card')]),
            priority(card(1, 'Test Bear'), question=7),
        ):
            with self.subTest(v=str(v)[:80]):
                self.assertEqual(coach.advise(Fake(None), v), UNREADABLE)

    def gone(self, p, code=0):
        """Close stdin, and see the process end within a second with nothing said."""
        start = time.monotonic()
        p.close()
        self.assertEqual(p.wait(), code, p.stderr())
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(p.raw, [])
        self.assertNotIn('Traceback', p.stderr())

    def test_ends_when_stdin_closes(self):
        server = Holding(self)
        p = run(self, 'ask')
        p.send(dict(url=server.url, model=MODEL, view=aimed()))
        self.assertTrue(server.asked.wait(WAIT), p.stderr())
        self.gone(p)
        self.assertTrue(server.closed.wait(WAIT))

    def test_ends_before_and_in_the_first_line(self):
        for mode in ('load', 'ask'):
            for half in (b'', b'{"url": null, "model"'):
                with self.subTest(mode=mode, half=half):
                    p = run(self, mode)
                    self.ready(p)
                    p.send(half)
                    self.gone(p, 2)

    def test_ends_while_the_model_is_looked_for(self):
        for mode in ('load', 'ask'):
            with self.subTest(mode):
                server = test_pilot.Server(self)
                server.hold_list.clear()
                self.addCleanup(server.release)
                p = run(self, mode)
                p.send(dict(url=server.url, model=MODEL, view=aimed()))
                server.wait_for('list')
                self.gone(p)

    def test_ignores_signals_of_the_terminal(self):
        server = test_pilot.Server(self, replies=[reply([1])], hold=0)
        self.addCleanup(server.release)
        p = run(self, 'ask')
        p.send(dict(url=server.url, model=MODEL, view=aimed()))
        server.wait_for(0)
        for s in (signal.SIGINT, signal.SIGHUP):
            p.process.send_signal(s)
        p.send(b'more on stdin changes nothing\n')
        server.release()
        self.assertEqual(p.line()['picks'], ['#0'])
        self.assertEqual(p.wait(), 0)

    def test_when_things_go_wrong(self):
        server = test_pilot.Server(self, replies=[reply([1])])
        nothing = dict(problem='No local model found.')
        self.assertEqual(self.ask('http://127.0.0.1:9', aimed()), nothing)
        # what play.py prints about it does not reach stdout, buffered or not
        loud = dict(PYTHONUNBUFFERED='1')
        self.assertEqual(self.ask(server.url, aimed(), 'qwen', env=loud), nothing)
        self.assertEqual(self.ask(None, aimed()), nothing)  # the two addresses, led to port 9
        for url, model in (('http://127.0.0.1:9', MODEL), (server.url, 'qwen'), (None, None)):
            self.assertEqual(self.said('load', dict(url=url, model=model)), nothing)
        lost = self.ask(test_pilot.Server(self, replies=[500]).url, aimed())
        self.assertEqual(list(lost), ['problem'])
        self.assertTrue(lost['problem'].startswith('the model server stopped answering (HTTP 500'))
        bad = test_pilot.Server(self, replies=['no idea'])
        self.assertEqual(self.ask(bad.url, aimed()), NO_ANSWER)
        self.assertEqual(len(bad.bodies), 2)
        before = len(server.paths)
        for v, problem in (
            (dict(error='x'), NOTHING),
            (view('name', [], 'NAME a card'), NOTHING),
            (view('choose', [], 'x'), NOTHING),
            (priority(card(1, 'Test Bear'), worked=None), NO_MATH),
            (priority(card(1, 'Test Bear'), worked=dict(failed=True)), NO_MATH),
            (5, UNREADABLE),
            (dict(aimed(), you=None), UNREADABLE),
            (priority(card(1, 'Test Bear'), card(1, 'Test Field')), dict(picks=['#1'], why=LAND)),
        ):
            with self.subTest(v=str(v)[:60]):
                self.assertEqual(self.ask(server.url, v), problem)
        self.assertEqual(len(server.paths), before)  # none of these asked the server anything

    def test_a_line_that_cannot_be_used(self):
        unusable = (b'\n', b'x\n', b'[1]\n', b'\xff\n', b'{}\n')
        unusable += (b'{"url": 5, "model": "a", "view": 1}\n',)
        for mode, bad in [(mode, bad) for mode in ('load', 'ask') for bad in unusable] + [
            ('load', b'{"url": "http://127.0.0.1:9"}\n'),
            ('ask', b'{"url": "http://127.0.0.1:9", "model": "a"}\n'),
            ('ask', b'{"url": "http://127.0.0.1:9", "model": ["Secret"], "view": {}}\n'),
        ]:
            with self.subTest(mode=mode, bad=bad):
                p = run(self, mode)
                p.send(bad)
                self.assertEqual(p.wait(), 2)
                self.assertEqual(p.raw, [])
                self.assertNotIn('Secret', p.stderr())
                self.assertNotIn('Traceback', p.stderr())

    def test_usage(self):
        for args in ((), ('seat',), ('ask', 'more'), ('--help',)):
            with self.subTest(args=args):
                p = run(self, *args)
                p.close()
                self.assertEqual(p.wait(), 2)
                self.assertEqual(p.raw, [])

    def test_the_model_is_asked_as_a_pilot_is(self):
        for ollama in (False, True):
            server = test_pilot.Server(self, replies=[reply([1])], ollama=ollama)
            server.state = 'not-loaded'
            self.assertEqual(self.ask(server.url, aimed())['picks'], ['#0'])
            body = server.bodies[0]
            sizes = body['options'] if ollama else body
            self.assertEqual(sizes['temperature'], 0.3)
            self.assertEqual(sizes['num_predict' if ollama else 'max_tokens'], 3000)
            if ollama:
                self.assertEqual(sizes['num_ctx'], 16384)
        self.assertFalse(os.path.exists(self.lms))  # ask never loads a model


def arm(help=True, ada=1, ben=1, draw=0, void=0, seat='Ada', low=0.1, high=0.5):
    return dict(seat=seat, help=help, ada=ada, ben=ben, draw=draw, void=void, low=low, high=high)


class Measured(Process):
    NONE = "This model has not been measured against Forge's AI, and neither has its advice."

    def folder(self, *records):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for i, (arms, more) in enumerate(records):
            r = dict(
                schema=1,
                date=f'2026-01-{i + 1:02d}T00:00:00Z',
                decks=['red', 'auras'],
                pilots=['local:m', 'ai'],
                finished=True,
                arms=arms,
            )
            with open(os.path.join(d, f'{9 - i}.json'), 'w') as f:
                json.dump(dict(r, **more), f)
        return d

    def test_newest_of_the_largest(self):
        # the numbers of the records in benchmarks/, which later runs may add to
        gemma = dict(pilots=['local:google/gemma-3-4b', 'ai'], decks=['red', 'control_lantern'])
        records = self.folder(
            ([arm(ada=9, ben=9)], gemma),
            (
                [
                    arm(ada=38, ben=62, low=0.29, high=0.48),
                    arm(help=False, ada=13, ben=87, low=0.08, high=0.21),
                ],
                gemma,
            ),
        )
        self.assertEqual(
            coach.measured(records, 'google/gemma-3-4b'),
            "As a pilot against Forge's AI it won 38 of 100 games with help (29% to 48%, red"
            ' against control_lantern) and 13 of 100 without (8% to 21%, red against'
            ' control_lantern). The coach has nearly the same help, so the first number is closer.'
            ' Its advice has not been measured.',
        )
        for name in ('google/gemma-3-12b', 'gemma-3-4b', 'ai'):
            self.assertEqual(coach.measured(records, name), self.NONE)
        said = "As a pilot against Forge's AI it won"
        tail = 'Its advice has not been measured.'
        one = f'(10% to 50%, red against auras)'
        for arms, text in (
            (
                [arm(ada=2, ben=3, draw=1)],
                f'{said} 2 of 6 games with help {one}. The coach has nearly the same help. {tail}',
            ),
            (
                [arm(help=False, ada=2)],
                f'{said} 2 of 3 games without help {one}. The coach has help that these games'
                f' did not have. {tail}',
            ),
        ):
            self.assertEqual(coach.measured(self.folder((arms, {})), 'm'), text)
        d = self.folder(
            ([arm(ada=5, ben=5)], {}),
            ([arm(ada=7, ben=3)], {}),  # as many games, and newer
            ([arm(ada=2, ben=1, void=50)], {}),  # void games do not count
            ([arm(ada=90, ben=10)], dict(finished=False)),
            ([arm(ada=90, ben=10)], dict(pilots=['local:m', 'local:n'])),
            ([arm(ada=90, ben=10)], dict(pilots=['m', 'ai'])),
            ([arm(ada=90, ben=10)], dict(pilots=['local:mm', 'ai'])),
            ([arm(ada=0, ben=0, void=9, help=False)], {}),
            ([dict(seat='Ada'), 5, arm(help=False, seat='Eve')], {}),
        )
        self.assertEqual(
            coach.measured(d, 'm'),
            f'{said} 7 of 10 games with help {one}. The coach has nearly the same help. {tail}',
        )
        # the model in the second seat: its wins, and its deck first
        d = self.folder(([arm(ada=1, ben=3, seat='Ben')], dict(pilots=['ai', 'cloud:m'])))
        turned = 'won 3 of 4 games with help (10% to 50%, auras against red)'
        self.assertIn(turned, coach.measured(d, 'm'))
        # a model that a server names by its file is named as a record names it
        d = self.folder(([arm()], {}))
        self.assertIn('won 1 of 2 games', coach.measured(d, '/models/m'))
        self.assertEqual(coach.measured(self.folder(), 'm'), self.NONE)

    def test_load(self):
        server = test_pilot.Server(self, models=['text-embedding', 'google/gemma-3-4b'])
        request = dict(url=server.url + '/v1/', model='gemma')
        said = self.said('load', request)
        other = test_pilot.Pilot(self, 'load')
        other.send(request)
        self.assertEqual(other.wait(), 0)
        self.assertEqual(said, dict(other.all()[0], measured=said['measured']))
        self.assertEqual(list(said), ['model', 'url', 'measured'])
        self.assertEqual(
            said['measured'],
            coach.measured(os.path.join(ROOT, 'benchmarks'), 'google/gemma-3-4b'),
        )
        self.assertIn("As a pilot against Forge's AI it won", said['measured'])
        self.assertFalse(os.path.exists(self.lms))  # it was loaded already
        # LM Studio is asked for a big enough context, as pilot.py asks it
        server.state = 'not-loaded'
        self.said('load', request)
        with open(self.lms) as f:
            self.assertEqual(f.read(), 'load google/gemma-3-4b --context-length 16384 -y\n')
        # no url: the two addresses on this computer
        said = self.said('load', dict(url=None, model=None), env=dict(STAND_INS=f'9 {server.port}'))
        self.assertEqual(
            (said['model'], said['url']), ('google/gemma-3-4b', 'http://127.0.0.1:11434')
        )


if __name__ == '__main__':
    unittest.main()
