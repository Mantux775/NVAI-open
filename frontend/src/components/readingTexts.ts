// Texte zum Vorlesen für „Selbst aufnehmen“ (seit 1.10.1), je Sprache der Sprachmodelle. Rund 10 bis 13 s in ruhigem Ton: So lange
// braucht Chatterbox für eine gute Stimmprobe, Qwen3-TTS nutzt die ganze Aufnahme. Ganze, ruhige Sätze ohne Namen und Zahlen, und in der
// Ich-Form ohne männliche oder weibliche Endung, damit jeder sie lesen kann. Was hier steht, geht wortgleich als voice_text mit.
import { getLang } from '../i18n'

const READ: Record<string, string[]> = {
  de: [
    'Heute nehme ich meine Stimme auf. Ich spreche ganz normal, so wie ich einem Freund etwas erzähle. Draußen ist es ruhig, und ich habe alle Zeit der Welt.',
    'Am frühen Morgen lag noch Nebel über dem See. Ein kleines Boot schaukelte am Steg, irgendwo rief ein Vogel, und der erste Kaffee des Tages schmeckte besser als sonst.',
    'Wer eine gute Geschichte erzählt, braucht keine großen Worte. Ein offenes Fenster, ein alter Schlüssel und eine Frage genügen, und schon möchte jeder wissen, wie es weitergeht.',
  ],
  en: [
    'Today I am recording my voice. I speak quite normally, the way I would tell a friend a story. It is quiet outside, and I have all the time in the world.',
    'Early in the morning there was still fog over the lake. A small boat rocked by the jetty, somewhere a bird was calling, and the first coffee of the day tasted better than usual.',
    'You do not need big words to tell a good story. An open window, an old key and one question are enough, and everybody wants to know what happens next.',
  ],
  fr: [
    'Aujourd’hui, j’enregistre ma voix. Je parle tout à fait normalement, comme si je racontais quelque chose à un ami. Dehors, tout est calme, et j’ai tout mon temps.',
    'Tôt le matin, la brume couvrait encore le lac. Une petite barque se balançait près du ponton, un oiseau chantait quelque part, et le premier café du jour avait meilleur goût que d’habitude.',
  ],
  es: [
    'Hoy grabo mi voz. Hablo con total normalidad, como si le contara algo a un amigo. Fuera todo está tranquilo y tengo todo el tiempo del mundo.',
    'Por la mañana temprano aún había niebla sobre el lago. Una barca pequeña se mecía junto al muelle, en algún lugar cantaba un pájaro, y el primer café del día sabía mejor que nunca.',
  ],
  it: [
    'Oggi registro la mia voce. Parlo in modo del tutto normale, come se raccontassi qualcosa a un amico. Fuori è tranquillo e ho tutto il tempo del mondo.',
    'La mattina presto c’era ancora la nebbia sul lago. Una piccola barca dondolava accanto al molo, da qualche parte cantava un uccello, e il primo caffè della giornata era più buono del solito.',
  ],
  pt: [
    'Hoje estou gravando a minha voz. Falo de um jeito normal, como se contasse uma história a um amigo. Lá fora está tudo calmo, e eu tenho todo o tempo do mundo.',
    'De manhã cedo ainda havia neblina sobre o lago. Um barquinho balançava junto ao cais, em algum lugar um pássaro cantava, e o primeiro café do dia estava melhor do que nunca.',
  ],
  ru: [
    'Сегодня я записываю свой голос. Я говорю совершенно обычно, так, как рассказываю что-нибудь другу. На улице тихо, и у меня сколько угодно времени.',
    'Рано утром над озером ещё стоял туман. У причала покачивалась маленькая лодка, где-то пела птица, и первый кофе за день казался вкуснее обычного.',
  ],
  zh: [
    '今天我来录制自己的声音。我用平常的语气说话，就像给朋友讲一件事。外面很安静，我有足够的时间。',
    '清晨，湖面上还笼罩着薄雾。一条小船在码头边轻轻摇晃，不知哪里传来鸟叫声，这天的第一杯咖啡比平时更香。',
  ],
  ja: [
    '今日は自分の声を録音します。友だちに話をするときのように、いつもどおりに話しています。外はとても静かで、時間はたっぷりあります。',
    '朝早く、湖にはまだ霧がかかっていました。小さなボートが桟橋のそばで揺れ、どこかで鳥が鳴いていて、その日最初のコーヒーはいつもよりおいしく感じました。',
  ],
  ko: [
    '오늘은 제 목소리를 녹음합니다. 친구에게 이야기를 들려주듯이 평소처럼 편하게 말하고 있어요. 밖은 조용하고, 시간은 아주 넉넉합니다.',
    '이른 아침, 호수 위에는 아직 안개가 끼어 있었습니다. 작은 배가 선착장 옆에서 흔들리고, 어디선가 새가 울고, 그날의 첫 커피는 평소보다 더 맛있었습니다.',
  ],
  tr: [
    'Bugün sesimi kaydediyorum. Bir arkadaşıma bir şey anlatır gibi, gayet normal konuşuyorum. Dışarısı sessiz ve bol bol vaktim var.',
    'Sabahın erken saatlerinde gölün üzerinde hâlâ sis vardı. Küçük bir tekne iskelenin yanında sallanıyor, bir yerlerde bir kuş ötüyordu ve günün ilk kahvesi her zamankinden daha güzeldi.',
  ],
  nl: ['Vandaag neem ik mijn stem op. Ik praat heel gewoon, zoals ik een vriend iets zou vertellen. Buiten is het rustig, en ik heb alle tijd van de wereld.'],
  pl: ['Dzisiaj nagrywam swój głos. Mówię zupełnie zwyczajnie, tak jak opowiadam coś przyjacielowi. Na zewnątrz jest cicho, a ja mam mnóstwo czasu.'],
  sv: ['I dag spelar jag in min röst. Jag pratar helt vanligt, precis som när jag berättar något för en vän. Det är lugnt utomhus, och jag har all tid i världen.'],
  da: ['I dag optager jeg min stemme. Jeg taler helt almindeligt, ligesom når jeg fortæller en ven noget. Udenfor er der stille, og jeg har al den tid, jeg skal bruge.'],
  no: ['I dag spiller jeg inn stemmen min. Jeg snakker helt vanlig, akkurat som når jeg forteller noe til en venn. Det er stille ute, og jeg har all verdens tid.'],
  fi: ['Tänään nauhoitan omaa ääntäni. Puhun aivan tavallisesti, niin kuin kertoisin jotakin ystävälle. Ulkona on hiljaista, ja minulla on kaikki maailman aika.'],
  el: ['Σήμερα ηχογραφώ τη φωνή μου. Μιλάω εντελώς φυσιολογικά, όπως όταν διηγούμαι κάτι σε έναν φίλο. Έξω έχει ησυχία, και έχω όλο τον χρόνο του κόσμου.'],
  ar: ['اليوم أسجّل صوتي. أتحدث بشكل طبيعي تمامًا، كما لو كنت أحكي قصة لصديق. الجو هادئ في الخارج، ولدي كل الوقت الذي أحتاجه.'],
  hi: ['यह मेरी आवाज़ की रिकॉर्डिंग है। मेरा बोलने का तरीका बिल्कुल सामान्य है, जैसे किसी दोस्त को कहानी सुनाते समय होता है। बाहर शांति है, और समय की कोई कमी नहीं है।'],
  ms: ['Hari ini saya merakam suara saya. Saya bercakap seperti biasa, seolah-olah bercerita kepada seorang kawan. Di luar sunyi, dan saya ada banyak masa.'],
  sw: ['Leo ninarekodi sauti yangu. Ninazungumza kwa kawaida kabisa, kama ninavyomsimulia rafiki yangu hadithi. Nje kuna utulivu, na nina muda wa kutosha.'],
}

/** Vorschläge zum Vorlesen; für eine unbekannte Sprache die englischen */
export const readingTexts = (lang: string): string[] => READ[lang] ?? READ.en

/** Sprache, in der jemand zuerst vorliest: die der Szene, sonst die zuletzt benutzte, sonst die der Oberfläche */
export function firstReadingLanguage(wanted: string | null | undefined, last: string | null): string {
  return [wanted, last, getLang()].find((x) => !!x && !!READ[x]) ?? 'en'
}
