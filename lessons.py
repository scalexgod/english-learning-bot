"""Мини-уроки грамматики с квизами.

LESSONS: список уроков. Каждый урок:
  title  — название темы
  body   — короткое объяснение на русском с примерами
  questions — список вопросов (текст, варианты, индекс правильного)
Квиз-вопрос урока выдаётся по порядку; уроки идут по кругу (номер сессии % len).
"""

LESSONS = [
    {
        "title": "Present Simple — факты и привычки",
        "body": (
            "Present Simple — про то, что бывает <b>обычно</b>: привычки, факты, расписания.\n"
            "• He <b>works</b> in a bank. — Он работает в банке.\n"
            "• I <b>don't like</b> coffee. — Я не люблю кофе.\n"
            "• <b>Does</b> she <b>play</b> tennis? — Она играет в теннис?\n\n"
            "⚠️ С he/she/it к глаголу добавляется <b>-s</b>: work → works."
        ),
        "questions": [
            ("She ___ to school every day.", ["go", "goes", "going", "gone"], 1),
            ("___ they like pizza?", ["Do", "Does", "Is", "Are"], 0),
            ("I ___ play football on Sundays.", ["don't", "doesn't", "isn't", "am not"], 0),
        ],
    },
    {
        "title": "Present Continuous — что происходит сейчас",
        "body": (
            "Present Continuous — действие происходит <b>прямо сейчас</b>: am/is/are + глагол<b>-ing</b>.\n"
            "• Look! It <b>is raining</b>. — Смотри, идёт дождь!\n"
            "• I <b>am reading</b> a book now. — Я сейчас читаю книгу.\n"
            "• They <b>aren't sleeping</b>. — Они не спят."
        ),
        "questions": [
            ("Look! It ___.", ["rains", "is raining", "rain", "rained"], 1),
            ("They ___ TV now.", ["watch", "are watching", "watches", "watched"], 1),
            ("I ___ studying today.", ["am not", "don't", "doesn't", "aren't"], 0),
        ],
    },
    {
        "title": "Past Simple — законченное прошлое",
        "body": (
            "Past Simple — действия в <b>прошлом</b> (вчера, в 2020, на прошлой неделе).\n"
            "• Правильные глаголы: +<b>-ed</b> → work → work<b>ed</b>.\n"
            "• Неправильные — своя форма: go → <b>went</b>, see → <b>saw</b>.\n"
            "• Вопрос и отрицание через <b>did</b> + первая форма: <b>Did</b> you <b>see</b> it? I <b>didn't go</b>."
        ),
        "questions": [
            ("We ___ to the sea last summer.", ["go", "went", "gone", "goes"], 1),
            ("___ you see that film?", ["Did", "Do", "Does", "Was"], 0),
            ("She didn't ___ the letter.", ["sent", "send", "sends", "sending"], 1),
        ],
    },
    {
        "title": "Future Simple — will",
        "body": (
            "Future Simple — <b>will</b> + глагол: предсказания, обещания, спонтанные решения.\n"
            "• I think it <b>will rain</b> tomorrow. — Думаю, завтра будет дождь.\n"
            "• I <b>will help</b> you! — Я помогу тебе!\n"
            "• Отрицание: <b>won't</b> = will not → They <b>won't come</b>."
        ),
        "questions": [
            ("I think it ___ tomorrow.", ["will rain", "rains", "rain", "rained"], 0),
            ("They ___ come to the party.", ["won't", "don't", "aren't", "didn't"], 0),
            ("___ you help me tomorrow?", ["Will", "Do", "Are", "Did"], 0),
        ],
    },
    {
        "title": "Артикли a / an / the",
        "body": (
            "• <b>a</b> — один из многих (исчисляемое, ед. число): This is <b>a</b> book.\n"
            "• <b>an</b> — если слово начинается с гласного ЗВУКА: <b>an</b> apple, <b>an</b> engineer.\n"
            "• <b>the</b> — когда понятно, о чём именно речь: <b>the</b> sun, <b>the</b> door of my room."
        ),
        "questions": [
            ("This is ___ interesting book.", ["a", "an", "the", "—"], 1),
            ("___ sun is bright today.", ["A", "An", "The", "—"], 2),
            ("She is ___ engineer.", ["a", "an", "the", "—"], 1),
        ],
    },
    {
        "title": "Множественное число",
        "body": (
            "• Обычно +<b>-s</b>: book → books.\n"
            "• После -s, -x, -ch, -sh → <b>-es</b>: box → box<b>es</b>.\n"
            "• Согласная + y → <b>-ies</b>: city → cit<b>ies</b>.\n"
            "• Исключения: child → <b>children</b>, man → <b>men</b>, foot → <b>feet</b>."
        ),
        "questions": [
            ("One child, two ___.", ["childs", "children", "childes", "childrens"], 1),
            ("I need three ___.", ["boxs", "boxes", "boxen", "boxies"], 1),
            ("City → cities, country → ___.", ["countrys", "countryes", "countries", "countris"], 2),
        ],
    },
    {
        "title": "Степени сравнения",
        "body": (
            "• Короткие прилагательные: +<b>-er</b> + <b>than</b> → fast → fast<b>er</b> than.\n"
            "• Длинные (3+ слога): <b>more</b> interesting than.\n"
            "• Превосходная: the <b>-est</b> / the <b>most</b>: the best, the most expensive.\n"
            "• Исключения: good → better → the best, bad → worse → the worst."
        ),
        "questions": [
            ("This film is ___ than that one.", ["interestinger", "more interesting", "most interesting", "the interesting"], 1),
            ("My car is ___ yours.", ["fast than", "faster than", "fastest", "more fast"], 1),
            ("She is the ___ student in class.", ["good", "better", "best", "goodest"], 2),
        ],
    },
    {
        "title": "Предлоги in / on / at",
        "body": (
            "• <b>in</b> — месяцы, годы, города: <b>in</b> May, <b>in</b> 2024, <b>in</b> Moscow.\n"
            "• <b>on</b> — дни и даты: <b>on</b> Monday, <b>on</b> 5 March.\n"
            "• <b>at</b> — точное время: <b>at</b> 7 o'clock, <b>at</b> night."
        ),
        "questions": [
            ("I was born ___ May.", ["in", "on", "at", "by"], 0),
            ("See you ___ Monday!", ["in", "on", "at", "to"], 1),
            ("The film starts ___ 7 o'clock.", ["in", "on", "at", "for"], 2),
        ],
    },
    {
        "title": "much / many, a few / a little",
        "body": (
            "• Исчисляемые (books, cars) → <b>many</b>, <b>a few</b> (немного).\n"
            "• Неисчисляемые (water, money) → <b>much</b>, <b>a little</b>.\n"
            "• How <b>much</b> water? How <b>many</b> books?"
        ),
        "questions": [
            ("How ___ water do you drink?", ["many", "much", "few", "some"], 1),
            ("There are ___ books on the shelf.", ["a little", "a few", "much", "any"], 1),
            ("I don't have ___ money.", ["many", "much", "few", "a few"], 1),
        ],
    },
    {
        "title": "Модальные глаголы can / must / should",
        "body": (
            "• <b>can</b> — умею / можно: I <b>can</b> swim. Can I go out?\n"
            "• <b>must</b> — должен (обязательно): You <b>must</b> be quiet here.\n"
            "• <b>should</b> — советую: You <b>should</b> sleep more.\n"
            "После них глагол БЕЗ to: can <b>swim</b> (не can to swim)."
        ),
        "questions": [
            ("I ___ swim very well.", ["can", "must", "should", "am"], 0),
            ("You ___ be quiet in the library.", ["must", "can", "am", "does"], 0),
            ("You ___ eat more fruit — it's good for you.", ["should", "must not", "can't", "are"], 0),
        ],
    },
    {
        "title": "There is / There are",
        "body": (
            "«Есть, находится»: <b>There is</b> + ед. число, <b>There are</b> + множ. число.\n"
            "• <b>There is</b> a park near my house.\n"
            "• <b>There are</b> many cars in the street.\n"
            "• Вопрос: <b>Is there</b> any milk? Отрицание: <b>There isn't</b> any milk."
        ),
        "questions": [
            ("___ a big park in our city.", ["There is", "There are", "It is", "This is"], 0),
            ("___ many cars in the street.", ["There is", "There are", "They are", "It is"], 1),
            ("Is there ___ milk in the fridge?", ["some", "any", "many", "few"], 1),
        ],
    },
    {
        "title": "Порядок слов в вопросах",
        "body": (
            "Вопрос = вопросительное слово + <b>вспомогательный глагол</b> + подлежащее + смысловой глагол:\n"
            "• Where <b>do</b> you <b>live</b>? — Где ты живёшь?\n"
            "• What <b>does</b> this word <b>mean</b>? — Что значит это слово?\n"
            "• С am/is/are вспомогательный не нужен: Why <b>is</b> she crying?"
        ),
        "questions": [
            ("Where ___ you live?", ["do", "are", "is", "does"], 0),
            ("___ does this word mean?", ["What", "Who", "Where", "When"], 0),
            ("Why ___ she crying?", ["is", "does", "has", "are"], 0),
        ],
    },
]
