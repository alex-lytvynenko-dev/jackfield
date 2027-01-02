// The two languages of the page. English is the key; {0}, {1}… stand for what is filled in.
// t("…") or t`…${x}…` translates a text of the page, say("…") one that came from the server.
const UK = {
  // sharing with phones and other computers
  "New devices are saved in {0}.": "Нові пристрої зберігаються в мережі {0}.", "Save them here instead": "Зберігати їх тут", "Save new devices here": "Зберігати нові пристрої тут", "receives new devices": "приймає нові пристрої",
  "Phones and other computers": "Телефони та інші комп’ютери", 
  "Get Tailscale": "Отримати Tailscale", "Looking for Tailscale…": "Пошук Tailscale…", "Turn on sharing": "Увімкнути спільний доступ", "Turning on…": "Вмикання…", "Turn off sharing": "Вимкнути спільний доступ", "Give permission in Tailscale": "Надати дозвіл у Tailscale",
  "The address will contain the name {0}. It is entered in a public register of certificates. If it says something about you, rename this Mac in Tailscale first. Only your own devices can open the address.": "Адреса міститиме ім’я {0}. Воно потрапить до публічного реєстру сертифікатів. Якщо воно щось розповідає про вас, спершу перейменуйте цей Mac у Tailscale. Відкрити адресу можуть лише ваші пристрої.",
  "Shared at {0}": "Доступно за адресою {0}", "While this Mac sleeps, the other devices show their last copy.": "Поки цей Mac спить, інші пристрої показують свою останню копію.", "Add a phone or computer": "Додати телефон або комп’ютер",
  "Scan this with the camera of the phone, or open the address and enter the code:": "Наведіть камеру телефона на цей код або відкрийте адресу та введіть код:", "The code works once, until {0}.": "Код діє один раз, до {0}.", "No other device is paired yet.": "Ще не додано жодного пристрою.",
  "Remove": "Прибрати", "Remove {0}? It loses access at once.": "Прибрати {0}? Пристрій одразу втратить доступ.", "last used {0}": "востаннє: {0}", "They can view and change networks, devices and the map. Setup, keys and passwords stay on this Mac.": "Вони можуть переглядати й змінювати мережі, пристрої та карту. Налаштування, ключі й паролі залишаються на цьому Mac.",
  "Pair this device": "Додати цей пристрій", "On the Mac, open Setup in Jackfield and press Add a phone or computer. Enter the code it shows.": "На Mac відкрийте «Налаштування» в Jackfield і натисніть «Додати телефон або комп’ютер». Введіть показаний код.", "Code": "Код", "Name of this device": "Назва цього пристрою", "Pair": "Додати",
  "Computer": "Комп’ютер", "Android phone": "Телефон Android", "Windows computer": "Комп’ютер Windows", "Linux computer": "Комп’ютер Linux",
  "This is the copy from {0}. Your Mac does not answer, so nothing can be changed.": "Це копія від {0}. Ваш Mac не відповідає, тому нічого не можна змінити.", "Your Mac does not answer, so nothing can be changed now.": "Ваш Mac не відповідає, тому зараз нічого не можна змінити.",
  "Your Mac does not answer": "Ваш Mac не відповідає", "It may be asleep or switched off, or Tailscale is not connected on this device. The page comes back by itself.": "Можливо, він спить чи вимкнений, або Tailscale на цьому пристрої не під’єднано. Сторінка оновиться сама.", "Your Mac does not answer, and this device has no copy of the data yet.": "Ваш Mac не відповідає, а на цьому пристрої ще немає копії даних.", "The login can only be entered on the Mac.": "Дані для входу можна ввести лише на Mac.",
  // several devices at once, questions at the first start, where the data is
  "One more question": "Ще одне запитання",
  "May an AI guess what your devices are?": "Чи може ШІ вгадувати, що це за пристрої?",
  "For each new device it suggests a name, type and model. For that, the recorded data of the device, such as its addresses, and your notes go to the AI provider. At first this is Anthropic, through Claude Code and your Claude plan. In Setup you can choose another one, also a model on this Mac.": "Для кожного нового пристрою він пропонує назву, тип і модель. Для цього записані дані пристрою, зокрема його адреси, і ваші нотатки надсилаються постачальнику ШІ. Спочатку це Anthropic, через Claude Code і ваш план Claude. У налаштуваннях можна вибрати іншого, зокрема модель на цьому Mac.",
  "Yes, guess": "Так, вгадувати",
  "No, send nothing": "Ні, нічого не надсилати",
  "Everything else works without it, and the button Ask the AI asks only when you press it.": "Усе інше працює і без цього, а кнопка «Запитати ШІ» надсилає запит, лише коли ви її натиснете.",
  "The AI guesses from now on. You can change this in Setup.": "Відтепер ШІ вгадуватиме. Це можна змінити в налаштуваннях.",
  "Nothing is sent. You can change this in Setup.": "Нічого не надсилатиметься. Це можна змінити в налаштуваннях.",
  "Plug in another device": "Під’єднати інший пристрій",
  "Add several by hand": "Додати кілька вручну",
  "Select": "Вибрати",
  "Select all": "Вибрати всі",
  "Set the type…": "Указати тип…",
  "Set room": "Указати",
  "1 device was deleted.": "1 пристрій видалено.",
  "Delete": "Видалити",
  "Done": "Готово",
  "{0} changed.": "Змінено: {0}.",
  "{0} were deleted.": "Видалено: {0}.",
  "{0} selected": "Вибрано: {0}",
  "Add {0}": "Додати {0}",
  "Add several devices": "Додати кілька пристроїв",
  "Several devices": "Кілька пристроїв",
  "Another line": "Ще один рядок",
  "Remove this line": "Прибрати цей рядок",
  "All connected to": "Усі під’єднані до",
  "Each one takes the next free port there.": "Кожен займе там наступний вільний порт.",
  "Press Enter after a name for the next line. It takes over the room. You can also paste a list from a spreadsheet, your router, another scanner or the command arp -a here, one device in each line.": "Натисніть Enter після назви, щоб перейти до наступного рядка. Приміщення перейде з попереднього. Сюди можна й вставити список з таблиці, роутера, іншого сканера чи команди arp -a, по одному пристрою в рядку.",
  "{0} read from the list. Check them before you add them.": "Прочитано зі списку: {0}. Перевірте їх, перш ніж додати.",
  "{0} added.": "Додано: {0}.",
  "Already there, by MAC address: {0}.": "Уже були тут, судячи з MAC-адреси: {0}.",
  "Your data and these copies are in this folder. Removing or updating the program does not touch it:": "Ваші дані та ці копії лежать у цій папці. Видалення чи оновлення програми її не зачіпає:",
  "Open the folder": "Відкрити папку",
  "An older copy stayed with the program in {0}. It is not used anymore.": "Старіша копія лишилася біля програми, у {0}. Вона більше не використовується.",
  "Use this Jackfield on a phone or another computer. The data stays on this Mac, and the connection goes through Tailscale, a private network between your own devices. It takes three steps:": "Користуйтеся цим Jackfield на телефоні або іншому комп’ютері. Дані лишаються на цьому Mac, а з’єднання йде через Tailscale, приватну мережу між вашими пристроями. Потрібні три кроки:",
  "Install Tailscale on this Mac and on the other device, and sign in to the same account on both.": "Установіть Tailscale на цьому Mac і на іншому пристрої та ввійдіть на обох в один обліковий запис.",
  "Turn on sharing here.": "Увімкніть тут спільний доступ.",
  "Scan the code that appears with the other device.": "Відскануйте іншим пристроєм код, який з’явиться.",
  "Connect to…": "Під’єднати до…",
  "Recently deleted": "Нещодавно видалене",
  "For an hour, unless Jackfield is closed before. After that there are the daily copies.": "Упродовж години, якщо не закрити Jackfield раніше. Далі є щоденні копії.",
  "The app": "Застосунок",
  "Start Jackfield when you log in to the Mac": "Запускати Jackfield під час входу в систему",
  "It then runs in the background, without a terminal, so that plug-ins are saved and paired phones can use it.": "Тоді він працює у фоні, без термінала: зберігає під’єднання і доступний доданим телефонам.",
  "Quit Jackfield": "Закрити Jackfield",
  "Quit Jackfield? Plug-ins are not saved and phones cannot use it until you start it again.": "Закрити Jackfield? Доки ви не запустите його знову, під’єднання не зберігатимуться, а телефони не матимуть доступу.",
  "With a Raspberry Pi, Jackfield works here as it is.": "З Raspberry Pi Jackfield працює тут і так.",
  "Open Jackfield when you log in to the Mac": "Відкривати Jackfield під час входу в систему",
  "It then waits in the menu bar. Closing the window leaves it running, so that plug-ins are saved and paired phones can use it.": "Тоді він чекає в рядку меню. Якщо закрити вікно, він працює далі: зберігає під’єднання і доступний доданим телефонам.",
  "New versions": "Нові версії",
  "Look for a new version once a day": "Шукати нову версію раз на день",
  "This is version {0}. GitHub is asked for the latest one. The question says nothing about you or your devices, and nothing is installed by itself.": "Це версія {0}. Про найновішу запитується GitHub. Запит нічого не говорить про вас чи ваші пристрої, і ніщо не встановлюється само.",
  "Version {0} is available": "Доступна версія {0}",
  "The program on this Mac that saves and shows your devices is not running. Open the app Jackfield again.": "Програма на цьому Mac, яка зберігає й показує ваші пристрої, не працює. Відкрийте застосунок Jackfield знову.",
  "Your devices and map are saved on this Mac. What you see below is from the last contact and cannot be changed until the control center runs again. Open the app Jackfield again.": "Ваші пристрої та карта збережені на цьому Mac. Нижче показано дані останнього з’єднання. Змінити їх можна буде, коли центр керування знову запрацює. Відкрийте застосунок Jackfield знову.",
  // header, status
  "Devices": "Пристрої", "Map": "Карта", "History": "Історія", "Setup": "Налаштування", "AI context": "Контекст для ШІ",
  "Loading the devices saved on this Mac…": "Завантаження пристроїв, збережених на цьому Mac…",
  "Analyzer running": "Аналізатор працює", "Analyzer stopped": "Аналізатор зупинено", "Connecting": "З’єднання", "on {0}": "на {0}", "to {0}": "з {0}", "Control center stopped": "Центр керування зупинено", "Pi offline": "Pi не в мережі", "Show the cause": "Показати причину",
  "The program on this Mac that saves and shows your devices is not running. Start it with ./jackfield in its folder.": "Програма на цьому Mac, яка зберігає й показує ваші пристрої, не працює. Запустіть її командою ./jackfield в її папці.",
  "The Pi does not answer. It may be switched off, still starting, or not on the Wi-Fi.": "Pi не відповідає. Можливо, його вимкнено, він ще запускається або не під’єднаний до Wi-Fi.",
  "The Mac cannot find the Pi under this name.": "Mac не може знайти Pi за цим іменем.", "The Pi is on, but does not accept SSH connections.": "Pi увімкнено, але він не приймає з’єднання SSH.",
  "The Pi answers, but the SSH sign-in failed.": "Pi відповідає, але вхід через SSH не вдався.", "The connection to the Pi was cut.": "З’єднання з Pi перервалося.", "The connection to the Pi failed.": "Не вдалося з’єднатися з Pi.",
  // words for devices
  "Hub (probably)": "Концентратор (імовірно)", "Unmanaged switch or hub": "Некерований комутатор або концентратор", "New device": "Новий пристрій", "WAN address not recorded": "Адресу WAN не записано", "The WAN address is not recorded.": "Адресу WAN не записано.",
  "never plugged in": "ще не під’єднувався", "connected": "під’єднано", "{0} s": "{0} с", "{0} min": "{0} хв", "{0} h": "{0} год", "low": "низька", "medium": "середня", "high": "висока",
  "seen in use": "помічено в роботі", "announced": "повідомив пристрій", "runs the network": "керує мережею", "asked for, so its usual address": "пристрій сам її запитав, тож це його звична адреса", "IPv6, this link only": "IPv6, лише на цьому кабелі", "temporary, from the analyzer": "тимчасова, від аналізатора",
  "Internet uplink": "Вихід в інтернет",
  // live port
  "Stop analyzer": "Зупинити аналізатор", "Stopping…": "Зупиняється…", "Start analyzer": "Запустити аналізатор", "Starting…": "Запускається…", "The analyzer is stopped": "Аналізатор зупинено",
  "The Pi's Ethernet port is in normal use and nothing is identified. The analyzer also starts again when the Pi reboots.": "Порт Ethernet на Pi працює у звичайному режимі, пристрої не розпізнаються. Після перезавантаження Pi аналізатор запуститься знову.",
  "The control center on this Mac does not answer": "Центр керування на цьому Mac не відповідає",
  "Your devices and map are saved on this Mac. What you see below is from the last contact and cannot be changed until the control center runs again. Start it with ./jackfield in its folder.": "Ваші пристрої та карта збережені на цьому Mac. Нижче показано дані останнього з’єднання. Змінити їх можна буде, коли центр керування знову запрацює. Запустіть його командою ./jackfield в його папці.",
  "The control center on this Mac does not answer. Your devices and map are saved there and come back as soon as it runs again.": "Центр керування на цьому Mac не відповідає. Ваші пристрої та карта збережені й з’являться, щойно він знову запрацює.",
  "Connecting to the analyzer…": "З’єднання з аналізатором…", "The Pi is not reachable": "Pi недоступний", "Try now": "Спробувати зараз",
  "Your devices and map are saved on this Mac, so you can go on viewing and editing them. The analyzer only identifies new devices. ": "Ваші пристрої та карта збережені на цьому Mac, тож їх і далі можна переглядати та змінювати. Аналізатор лише розпізнає нові пристрої. ",
  "A device is connected": "Пристрій під’єднано", "Its network was deleted. Unplug the cable and plug it in again to identify the device in this network.": "Його мережу видалено. Від’єднайте кабель і під’єднайте знову, щоб розпізнати пристрій у цій мережі.",
  "No cable": "Кабель не під’єднано", "Plug the Pi into a device with an Ethernet cable to identify it.": "З’єднайте Pi з пристроєм кабелем Ethernet, щоб його розпізнати.",
  "This cable leads to your main LAN": "Цей кабель веде до вашої основної мережі", "The Pi reports over that network, so nothing on it is analyzed or saved.": "Через цю мережу Pi надсилає дані, тому в ній нічого не аналізується і не зберігається.",
  "The link is up, but nothing answers": "З’єднання є, але ніхто не відповідає", "Cable connected, waiting for the device to speak": "Кабель під’єднано, очікуємо на відповідь пристрою",
  "This is probably an unmanaged switch or hub with nothing else plugged in. It could also be a device that is asleep or still starting. Plug a device into the switch and it will show up here.": "Імовірно, це некерований комутатор або концентратор, до якого більше нічого не під’єднано. Або ж пристрій спить чи ще запускається. Під’єднайте до комутатора якийсь пристрій, і він з’явиться тут.",
  "Most devices answer within a few seconds. One that is still starting up takes longer.": "Більшість пристроїв відповідає за кілька секунд. Пристрою, який ще запускається, потрібно більше часу.",
  "{0} separate devices answer through this one cable, and no switch or router introduces itself. ": "Через один цей кабель відповідають окремі пристрої ({0}), але жоден комутатор чи маршрутизатор себе не назвав. ", "The link is half duplex, which suggests a hub.": "З’єднання напівдуплексне, що вказує на концентратор.",
  "Behind it": "За ним", " and {0} more": " та ще {0}", "{0} more": "ще {0}", "Link": "З’єднання", "Saved in the network {0}, which received new devices when you plugged it in.": "Збережено в мережі {0}, яка приймала нові пристрої під час під’єднання.", "Add to this network": "Додати до цієї мережі", "Open details": "Докладніше",
  "not set": "не вказано", "AI guess, {0} confidence": "Припущення ШІ, впевненість {0}", "AI is thinking…": "ШІ думає…", "IP address": "IP-адреса", "{0} (lent by the analyzer)": "{0} (тимчасово від аналізатора)", "none yet": "ще немає", "MAC address": "MAC-адреса", "Vendor": "Виробник", "none (random address)": "немає (випадкова адреса)", "unknown": "невідомо",
  "Hostname": "Ім’я в мережі", "Identified in": "Розпізнано за", "Port number": "Номер порту", "Label": "Мітка", "The device calls it {0}.": "Пристрій називає його {0}.", "New port, added to this device.": "Новий порт, додано до цього пристрою.", "It is a different device": "Це інший пристрій", "Ask again": "Запитати ще раз", "Asking the device again.": "Запитуємо пристрій ще раз.",
  // networks
  "Cancel": "Скасувати", "This is not a saved network file.": "Це не файл збереженої мережі.", "New network…": "Нова мережа…", "Name of the new network": "Назва нової мережі", "Create": "Створити", "Rename…": "Перейменувати…", "New name": "Нова назва", "Rename": "Перейменувати", "Save a copy…": "Зберегти копію…", "Name of the copy": "Назва копії", "{0} copy": "{0} копія", "Save copy": "Зберегти копію",
  "Save to a file": "Зберегти у файл", "Open a file…": "Відкрити файл…", "Delete…": "Видалити…", "Delete {0} with its {1}, map and history? You can undo it right afterwards.": "Видалити {0} ({1}) разом із картою та історією? Одразу після цього можна скасувати видалення.", "Delete network": "Видалити мережу", "Changes are saved as you make them.": "Зміни зберігаються одразу.",
  // devices
  "Sort by": "Сортування", "Last seen first": "Спочатку останні", "By name": "За назвою", "By room": "За приміщенням", "Devices ({0})": "Пристрої ({0})", "Add switch": "Додати комутатор", "Add device": "Додати пристрій", "Device": "Пристрій", "Room": "Приміщення", "Last seen": "Востаннє", "Show {0}": "Показати {0}", "Hide {0}": "Сховати {0}", "active": "активний", "reserve": "резервний",
  "Is this a port of {0}?": "Це порт пристрою {0}?", "not recorded": "не записано", "in {0}": "у групі {0}", "not connected": "не під’єднано", "Nothing identified yet. Connect the first device to the analyzer.": "Ще нічого не розпізнано. Під’єднайте перший пристрій до аналізатора.", "{0}, port {1}": "{0}, порт {1}", "Port {0}": "Порт {0}", "Close": "Закрити",
  "Add a switch": "Додати комутатор", "Add a device": "Додати пристрій", "Name": "Назва", "for example Bar switch": "наприклад, Комутатор у барі", "Type": "Тип", "Model": "Модель", "for example TP-Link TL-SG108": "наприклад, TP-Link TL-SG108", "Number of ports": "Кількість портів", "MAC address, if it is on the label": "MAC-адреса, якщо вона є на наклейці",
  "With the MAC address, the analyzer recognizes the device when you plug it in later.": "За MAC-адресою аналізатор упізнає пристрій, коли ви під’єднаєте його пізніше.", "Its uplink goes to": "Куди веде його кабель до інтернету", "Connected to": "Під’єднано до", "Notes for you and the AI": "Нотатки для вас і ШІ", "After adding it, click on a port to connect it to a port of another device.": "Після додавання натисніть на порт, щоб з’єднати його з портом іншого пристрою.",
  // AI context
  "For example: This is a restaurant. Two TP-Link switches: one behind the bar, one in the office. The MikroTik belongs to the internet provider. All cameras are Hikvision.": "Наприклад: Це ресторан. Два комутатори TP-Link: один за баром, другий в офісі. MikroTik належить інтернет-провайдеру. Усі камери Hikvision.",
  "Tell the AI what you know about {0}. It reads this with every guess in this network.": "Розкажіть ШІ, що ви знаєте про {0}. Він читає це перед кожним припущенням у цій мережі.", "Context": "Контекст", "What concerns a single device goes into that device's notes. The text is sent to the AI provider chosen in Setup.": "Те, що стосується одного пристрою, пишіть у його нотатках. Текст надсилається постачальнику ШІ, вибраному в налаштуваннях.",
  "Saved. It is used from the next guess on.": "Збережено. Буде враховано, починаючи з наступного припущення.", "Save": "Зберегти", "Saved. The AI is looking at {0} again.": "Збережено. ШІ ще раз розглядає {0}.", "Save and guess {0} again": "Зберегти й розпізнати знову {0}",
  // opinion
  "Ask the AI": "Запитати ШІ", "Ask the AI about this network": "Запитати ШІ про цю мережу", "Your question": "Ваше запитання", "For example: What happens if the TL-SG108 fails?": "Наприклад: Що буде, якщо TL-SG108 вийде з ладу?",
  "It reads the map with all devices, ports, addresses, notes and your notes for the AI, which go to the AI provider chosen in Setup. It only advises and changes nothing.": "ШІ читає карту з усіма пристроями, портами, адресами, нотатками та контекстом. Ці дані надсилаються постачальнику, вибраному в налаштуваннях. ШІ лише радить і нічого не змінює.",
  "What do you think of this network?": "Що ви думаєте про цю мережу?", "Get an opinion on the network": "Отримати думку про мережу", "AI is thinking… This can take a minute.": "ШІ думає… Це може тривати хвилину.", "Try again": "Спробувати ще раз", "Ask": "Запитати", "New opinion": "Нова думка", "Clear": "Очистити",
  // uplink group
  "{0} is active now.": "Тепер активний {0}.", "Active since": "Активний з", "Router": "Маршрутизатор", "Until": "До", "now": "зараз",
  "Routers that stand in for each other share one place at the top of the map. Everything below stays as it is when you switch between them.": "Маршрутизатори, які замінюють один одного, мають спільне місце вгорі карти. Коли ви перемикаєтеся між ними, решта карти не змінюється.",
  "Active now": "Зараз активний", "choose a router…": "виберіть маршрутизатор…", "In reserve": "У резерві", "none yet": "ще немає", "Create uplink group": "Створити групу", "Make active": "Зробити активним", "Take out": "Вилучити", "The analyzer cannot notice a switch by itself, so press Make active when you change over.": "Аналізатор не може сам помітити перемикання, тому натисніть «Зробити активним», коли перемикаєтеся.",
  "Add a router": "Додати маршрутизатор", "choose…": "виберіть…", "Cables to the rest of the network": "Кабелі до решти мережі", "One cable stands for the router that is active. If both routers stay plugged in, add a second cable: click on a port of the other device and choose this group and \"Add port\".": "Один кабель належить тому маршрутизатору, який зараз активний. Якщо обидва маршрутизатори залишаються під’єднаними, додайте другий кабель: натисніть на порт іншого пристрою, виберіть цю групу та «Додати порт».",
  "Name of the group": "Назва групи", "Which router was active": "Який маршрутизатор був активним", "Remove the group {0}? The routers stay, and the active one keeps the cables.": "Прибрати групу {0}? Маршрутизатори залишаться, а кабелі збереже активний.", "Remove the group": "Прибрати групу",
  // joining
  "Move into another device": "Перенести в інший пристрій", "{0} ({1}) becomes a port of the device you choose. Its MAC address, IP address, cable connections, notes and history move along, and this entry disappears.": "{0} ({1}) стане портом вибраного пристрою. Його MAC-адреса, IP-адреса, з’єднання, нотатки та історія перейдуть туди, а цей запис зникне.",
  "{0} becomes a port of the device you choose. Its number, cable connections, notes and history move along, and this entry disappears.": "{0} стане портом вибраного пристрою. Його номер, з’єднання, нотатки та історія перейдуть туди, а цей запис зникне.",
  "Moved. The next time you plug into this port, it is recognized as part of this device.": "Перенесено. Наступного разу цей порт буде розпізнано як частину цього пристрою.", "It is a port of": "Це порт пристрою", "choose the device…": "виберіть пристрій…", "Port number there, counted from left to right": "Номер порту там, рахуючи зліва направо", "Label, for example WAN (optional)": "Мітка, наприклад WAN (необов’язково)", "Move": "Перенести", "No, a separate device": "Ні, окремий пристрій",
  // ports and cables
  "Its port": "Його порт", "Change connection": "Змінити з’єднання", "Connect": "З’єднати", ", in use by {0}": ", зайнятий: {0}", "Add port {0}": "Додати порт {0}", "choose a device…": "виберіть пристрій…", "On ": "Пристрій: ",
  "This port leads towards the internet. Its real IP address is not recorded: the analyzer only sees it when the device keeps using it on this cable.": "Цей порт веде до інтернету. Його справжню IP-адресу не записано: аналізатор бачить її, лише якщо пристрій і далі використовує її на цьому кабелі.", "IP address of this port behind each router": "IP-адреса цього порту за кожним маршрутизатором", "not known": "невідомо", "The dashboard shows the one that belongs to the active router.": "Показується та, що належить активному маршрутизатору.",
  "Connected to ": "Під’єднано до ", "Disconnect": "Роз’єднати", "Not connected": "Не під’єднано", "Connect to a different device": "З’єднати з іншим пристроєм", "Connect to device": "З’єднати з пристроєм", "Each port takes one cable. Ports in use cannot be chosen.": "У кожному порту лише один кабель. Зайняті порти вибрати не можна.", "There is no other device in this network yet.": "У цій мережі ще немає інших пристроїв.", "Number, counted from left to right": "Номер, рахуючи зліва направо",
  "Cable color": "Колір кабелю", "Green": "Зелений", "Blue": "Синій", "Red": "Червоний", "Orange": "Помаранчевий", "Yellow": "Жовтий", "Purple": "Фіолетовий", "Pink": "Рожевий", "Grey": "Сірий",
  "Number of port {0}": "Номер порту {0}", "Label of port {0}": "Мітка порту {0}", "no MAC address": "немає MAC-адреси", "plugged in {0}": "під’єднували {0}", "Connect…": "З’єднати…", "This address belongs to a different device": "Ця адреса належить іншому пристрою", "Separate": "Відокремити", "Remove port {0}": "Прибрати порт {0}", "Remove": "Прибрати", "Its ports": "Його порти",
  "Click on a connection to change it. A port you plug the analyzer into is added here once, with its MAC address if it has its own.": "Натисніть на з’єднання, щоб його змінити. Порт, до якого ви під’єднуєте аналізатор, додається сюди один раз, разом із MAC-адресою, якщо вона в нього своя.", "Number of the new port": "Номер нового порту", "Label of the new port": "Мітка нового порту", "MAC address of the new port": "MAC-адреса нового порту", "MAC address, if known": "MAC-адреса, якщо відома", "Add port": "Додати порт",
  "Is another entry a port of this device?": "Чи є інший запис портом цього пристрою?", "Join {0} ({1}) into {2}? Its MAC address becomes a port, and its notes and history move here.": "Об’єднати {0} ({1}) з {2}? Його MAC-адреса стане портом, а нотатки та історія перейдуть сюди.", "choose the entry to join…": "виберіть запис…",
  // details
  "Anything you know: label on the case, where the cable goes…": "Усе, що ви знаєте: напис на корпусі, куди веде кабель…", "This is a port of another device…": "Це порт іншого пристрою…", "The active router": "Активний маршрутизатор", "A reserve router": "Резервний маршрутизатор", " of ": " групи ", "as guessed ({0})": "за припущенням ({0})", "Main IP address": "Основна IP-адреса",
  "Your choice. Empty the field to go back to automatic.": "Ваш вибір. Очистьте поле, щоб повернутися до автоматичного.", "Chosen automatically: the WAN address if it is known, otherwise the LAN address.": "Вибрано автоматично: адреса WAN, якщо вона відома, інакше адреса LAN.", "Also known: {0}.": "Також відомі: {0}.", "from the label, if there is one": "з наклейки, якщо вона є", "What the analyzer recorded": "Що записав аналізатор",
  "none, the address is random": "немає, адреса випадкова", "IP addresses": "IP-адреси", "Neighbor data": "Дані сусіда", "Switch": "Комутатор", "Its network": "Його мережа", "Open ports": "Відкриті порти", "Web pages": "Вебсторінки", "Banners": "Банери", "Services": "Служби", "Details": "Подробиці", "DHCP class": "Клас DHCP", "DHCP options": "Опції DHCP", "First seen": "Уперше",
  "Assumed, because several devices answered through one cable. A switch like this has no address, so its brand and model cannot be detected.": "Припущення, бо через один кабель відповіло кілька пристроїв. Такий комутатор не має адреси, тож його марку й модель визначити неможливо.", "Link: {0}.": "З’єднання: {0}.", "Last seen: {0}.": "Востаннє: {0}.", "Added by hand, never connected to the analyzer.": "Додано вручну, до аналізатора не під’єднувався.",
  "Seen behind it ({0})": "Помічено за ним ({0})", "Unknown": "Невідомий", "Open": "Відкрити", "Add to map": "Додати на карту", "Delete device": "Видалити пристрій",
  "AI guess: {0}": "Припущення ШІ: {0}", "{0} confidence": "впевненість {0}", "It would help to know: ": "Було б корисно знати: ", "No AI guess yet.": "ШІ ще не розглядав цей пристрій.", "Guess again": "Припустити ще раз", "Use this": "Прийняти",
  // map
  "and {0} more": "та ще {0}", "Network map": "Карта мережі", "{0}, port {1} to {2}, port {3}": "{0}, порт {1} – {2}, порт {3}", "Not connected on the map yet. Drag a device onto the one it is wired to.": "Ще не з’єднані на карті. Перетягніть пристрій на той, до якого він під’єднаний.", "Uplink": "Вихід в інтернет", "Add uplink group": "Додати групу виходу в інтернет", "Save as SVG": "Зберегти як SVG", "Save as PDF": "Зберегти як PDF",
  "from {0}, {1}": "від {0}, {1}", "IP address {0}": "IP-адреса {0}", "DHCP lease": "оренда DHCP", "earlier DHCP lease, not connected now": "попередня оренда DHCP, зараз не під’єднано", "seen on the network": "помічено в мережі",
  "Addresses in its network": "Адреси в його мережі", "When the analyzer gets an address from this router, it asks all addresses in the router's network who is there, and fills in the known devices by MAC address. Devices that are switched off do not answer.": "Коли аналізатор отримує адресу від цього маршрутизатора, він опитує всі адреси в його мережі та заповнює адреси відомих пристроїв за MAC-адресами. Вимкнені пристрої не відповідають.",
  "Asked {0}, {1}: {2} devices answered.": "Опитано {0}, {1}: відповіло пристроїв — {2}.", "Read from the router {0}.": "Зчитано з маршрутизатора {0}.", "The analyzer recorded {0} for this port. If you change it, the analyzer will not recognize this port by that address anymore. Change it?": "Аналізатор записав для цього порту {0}. Якщо змінити адресу, він більше не впізнаватиме порт за попередньою. Змінити?", "dynamic": "динамічна", "dyn.": "дин.", "WAN address is dynamic": "Адреса WAN динамічна", "WAN address": "Адреса WAN", "LAN address": "Адреса LAN", "The WAN address is dynamic, it changes from time to time": "Адреса WAN динамічна, час від часу змінюється",
  "This is the WAN address behind {0}, the active router.": "Це адреса WAN за активним маршрутизатором {0}.", "WAN is the side towards the internet, LAN the device's own network. Grey addresses were found by the analyzer. What you enter replaces them, and an emptied field goes back to them.": "WAN — це бік інтернету, LAN — власна мережа пристрою. Сірим показано адреси, які знайшов аналізатор. Введене вами замінює їх, а якщо очистити поле, вони повернуться.",
  "Filled in automatically. Enter one here if it is wrong or missing.": "Заповнюється автоматично. Введіть адресу тут, якщо вона неправильна або відсутня.", "Address shown first": "Яку адресу показувати першою", "Automatic, WAN if known": "Автоматично: WAN, якщо відома",
  "MAC address of this port": "MAC-адреса цього порту", "MAC address of {0}": "MAC-адреса пристрою {0}", "answered the analyzer": "відповів аналізатору", "random address": "випадкова адреса", "Search again": "Шукати ще раз", "Searching. New devices appear here within 15 seconds.": "Пошук. Нові пристрої з’являться тут упродовж 15 секунд.",
  "With the password of the router (optional)": "З паролем маршрутизатора (необов’язково)", "With a login the dashboard also reads the address list of the router itself, which can include devices that are off. It never changes the router.": "Маючи вхід, панель також зчитує список адрес самого маршрутизатора, де можуть бути й вимкнені пристрої. Вона нічого в ньому не змінює.",
  "Not on your map yet ({0})": "Ще немає на карті ({0})", "Say which device each one is. Its MAC address is then saved, and the address follows by itself. To tell them apart, switch one on or off and search again.": "Укажіть, що це за пристрої. MAC-адресу буде збережено, а IP-адреса заповнюватиметься сама. Щоб розрізнити їх, увімкніть або вимкніть один і шукайте ще раз.",
  "Connect the analyzer to this router first.": "Спочатку під’єднайте аналізатор до цього маршрутизатора.", "Which device is {0}?": "Який це пристрій, {0}?", "A new device": "Новий пристрій", "port {0}": "порт {0}", "Reading…": "Зчитування…", "Read now": "Зчитати зараз", "Login: {0}": "Вхід: {0}", 
  "User name in the router": "Ім’я користувача в маршрутизаторі", "Password": "Пароль", "saved, leave empty to keep it": "збережено, залиште порожнім, щоб не змінювати", "The password stays in the Keychain of this Mac. The analyzer does not get to see it.": "Пароль зберігається у В’язці ключів цього Mac. Аналізатор його не бачить.", "Save login": "Зберегти вхід", "Forget login": "Забути вхід",
  "The router needs a user who may only read, and its encrypted API turned on. In WinBox open New Terminal and enter these lines, with a password of your own:": "Маршрутизатору потрібен користувач лише з правом читання та ввімкнений зашифрований API. У WinBox відкрийте New Terminal і введіть ці рядки зі своїм паролем:", "Preparing…": "Готується…", "The map fills as you connect devices to the analyzer.": "Карта заповнюється, коли ви під’єднуєте пристрої до аналізатора.",
  "Port {0} is connected to port {1} of {2}. Click on a port to change it.": "Порт {0} з’єднано з портом {1} пристрою {2}. Натисніть на порт, щоб це змінити.",
  // history
  "Your main LAN, not analyzed": "Ваша основна мережа, не аналізується", "Nothing answered, perhaps an empty switch": "Ніхто не відповів, можливо, порожній комутатор", "Plugged in": "Під’єднання", "Connected": "Під’єднано", "Lasted": "Тривалість", "Deleted device": "Видалений пристрій", "Every cable you plug in is listed here.": "Тут з’являється кожне під’єднання кабелю.",
  // setup
  "Saved.": "Збережено.", "Filled in when the analyzer finds it. You can change it, and what you enter stays when the device is plugged in again.": "Заповнюється, коли аналізатор знаходить адресу. Її можна змінити, і введене вами залишиться після наступного під’єднання.",
  "WAN is the side towards the internet, LAN the device's own network.": "WAN — це бік інтернету, LAN — власна мережа пристрою.", "Back to the recorded {0}": "Повернути записану {0}", "IP address of this port": "IP-адреса цього порту", "IP address of {0}": "IP-адреса пристрою {0}", "Recorded address {0}": "Записано адресу {0}", "Automatic": "Автоматично",
  "card {0}": "карта {0}", "wireless": "бездротова", "Wireless": "Бездротова", "This is a wireless card, so it needs no cable.": "Це бездротова карта, кабель їй не потрібен.",
  "Is another entry a network card of this device?": "Інший запис є мережевою картою цього пристрою?", "Network cards ({0})": "Мережеві карти ({0})", "Card {0}": "Карта {0}", "Label of card {0}": "Мітка карти {0}", "Remove card {0}": "Вилучити карту {0}",
  "Remove card {0} with its addresses and its cable?": "Вилучити карту {0} разом з її адресами та кабелем?", "Add network card": "Додати мережеву карту", "Add Wi-Fi card": "Додати карту Wi-Fi",
  "Each card has its own IP and MAC address. They are filled in when the analyzer finds them. You can change them, and what you enter stays when the device is plugged in again.": "Кожна карта має власні IP- та MAC-адреси. Вони заповнюються, коли аналізатор їх знаходить. Їх можна змінити, і введене вами залишиться після наступного під’єднання.",
  "The dashboard was updated.": "Панель оновлено.", "Show the new version": "Показати нову версію", "SSH host": "Адреса SSH", "A name from your SSH config or user@address. It must sign in with a key, without a password.": "Ім’я з вашої конфігурації SSH або користувач@адреса. Вхід має відбуватися за ключем, без пароля.", "Install or update the agent": "Встановити або оновити агент", "Remove the agent from {0}? Its Ethernet port returns to normal use. Findings saved on this Mac stay.": "Видалити агент із {0}? Його порт Ethernet повернеться до звичайної роботи. Дані, збережені на цьому Mac, залишаться.", "Remove it": "Видалити",
  "Works for any Raspberry Pi with Raspberry Pi OS 12 or newer that is on Wi-Fi. The agent takes over its Ethernet port. After installing, the dashboard switches to that Pi.": "Підходить для будь-якого Raspberry Pi з Raspberry Pi OS 12 або новішою, під’єднаного до Wi-Fi. Агент бере на себе його порт Ethernet. Після встановлення панель перемкнеться на цей Pi.",
  "AI": "ШІ", "Provider": "Постачальник", "Address": "Адреса", "{0} models found. Pick one in the Model field.": "Знайдено моделей: {0}. Виберіть одну в полі «Модель».", "The provider lists no models.": "Постачальник не показує жодної моделі.", "Save and list its models": "Зберегти й показати його моделі", "This computer offers no password store, so saved passwords and keys are in a file that only your account can read:": "На цьому комп’ютері немає сховища паролів, тож збережені паролі та ключі лежать у файлі, який може прочитати лише ваш обліковий запис:", "API key (saved in the Keychain, leave empty to keep it)": "Ключ API (збережено у «В’язці ключів», залиште порожнім, щоб не змінювати)", "API key (a local model usually needs none)": "Ключ API (локальній моделі зазвичай не потрібен)", "API key": "Ключ API", "Remove the saved key": "Видалити збережений ключ", "Guess automatically when a new device is connected": "Розпізнавати автоматично, коли під’єднано новий пристрій",
  "Uses your Claude plan's limits through Claude Code. The recorded data of the device goes to Anthropic.": "Використовує ліміти вашого плану Claude через Claude Code. Записані дані пристрою надсилаються до Anthropic.", "Billed to your API account. The recorded data of the device goes to Anthropic.": "Оплачується з вашого рахунку API. Записані дані пристрою надсилаються до Anthropic.", "The recorded data of the device goes to the address above.": "Записані дані пристрою надсилаються на вказану вище адресу.",
  "Working on {0}…": "Триває робота на {0}…", "Done on {0}.": "Готово на {0}.", "This did not work on {0}.": "Не вдалося виконати на {0}.",
  "Claude subscription (Claude Code on this Mac)": "Підписка Claude (Claude Code на цьому Mac)", "Anthropic API key": "Ключ API Anthropic", "OpenAI-compatible (local model or another provider)": "Сумісний з OpenAI (локальна модель або інший постачальник)",
  // the Mac itself as the analyzer
  "Analyzer": "Аналізатор", "Devices are connected to": "Пристрої під’єднуються до", "a Raspberry Pi": "Raspberry Pi", "this Mac, directly": "цього Mac, напряму", "this Mac": "цьому Mac", "on this Mac": "на цьому Mac", "No Ethernet port": "Немає порту Ethernet",
  "Ethernet port": "Порт Ethernet", "Automatic: the one with a cable": "Автоматично: той, у якому є кабель", "not plugged in": "не під’єднано", "Set up this Mac": "Налаштувати цей Mac", "Set up this Mac again": "Налаштувати цей Mac ще раз",
  "This Mac has no Ethernet port right now. Plug in a USB-Ethernet adapter.": "Зараз цей Mac не має порту Ethernet. Під’єднайте адаптер USB-Ethernet.",
  "While the analyzer runs, macOS does not use this port, so the Mac needs Wi-Fi or a second port for its own connection. When the analyzer stops, the port is back in normal use.": "Поки аналізатор працює, macOS не користується цим портом, тож для власного з’єднання Mac потрібен Wi-Fi або другий порт. Коли аналізатор зупиняється, порт знову працює у звичайному режимі.",
  "Needed once. macOS asks for an administrator password, because only an administrator may read an Ethernet port directly. The list of device vendors is downloaded as well.": "Потрібно лише один раз. macOS запитає пароль адміністратора, бо лише адміністратор може напряму читати порт Ethernet. Також буде завантажено список виробників пристроїв.",
  "Remove the direct connection from this Mac? Saved findings stay.": "Видалити пряме під’єднання з цього Mac? Збережені дані залишаться.",
  "The Ethernet port of this Mac is in normal use and nothing is identified. The analyzer also starts again the next time you start Jackfield.": "Порт Ethernet цього Mac працює у звичайному режимі, пристрої не розпізнаються. Аналізатор запуститься знову також під час наступного запуску Jackfield.",
  "The Ethernet port of this Mac is not available": "Порт Ethernet цього Mac недоступний", "Connect this Mac to a device with an Ethernet cable to identify it.": "З’єднайте цей Mac з пристроєм кабелем Ethernet, щоб його розпізнати.",
  "This Mac is on that network already, so nothing on it is analyzed or saved.": "Цей Mac уже під’єднано до цієї мережі, тому в ній нічого не аналізується і не зберігається.", "The analyzer on this Mac ended with an error.": "Аналізатор на цьому Mac завершився з помилкою.",
  "Port and address": "Порт і адреса", "Zoom in": "Збільшити", "Zoom out": "Зменшити", "Whole map": "Уся схема",
  "Not connected on the map yet. Hold a device, then drag it onto the one it is wired to.": "Ще не з’єднано на схемі. Утримуйте пристрій, а тоді перетягніть його на той, до якого він підключений.",
  // the frame of the page, search, first start
  "Notes for the AI": "Нотатки для ШІ",
  "More": "Ще",
  "Add": "Додати",
  "Look: as the system": "Вигляд: як у системі",
  "Look: light": "Вигляд: світлий",
  "Look: dark": "Вигляд: темний",
  "Search": "Пошук",
  "Connected now": "Під’єднано зараз",
  "What will you plug your devices into?": "До чого ви під’єднуватимете пристрої?",
  "Jackfield identifies whatever is at the other end of an Ethernet cable. Choose where that cable goes. You can change it later in Setup.": "Jackfield розпізнає те, що на іншому кінці кабелю Ethernet. Виберіть, куди веде цей кабель. Згодом це можна змінити в налаштуваннях.",
  "This Mac": "Цей Mac",
  "The quickest way. It needs an Ethernet port or a USB-Ethernet adapter, and Wi-Fi or a second port for the Mac itself.": "Найшвидший спосіб. Потрібен порт Ethernet або адаптер USB-Ethernet, а для самого Mac — Wi-Fi або другий порт.",
  "A Raspberry Pi": "Raspberry Pi",
  "Carry it from device to device while the Mac stays where it is. It needs Wi-Fi and SSH.": "Носіть його від пристрою до пристрою, а Mac залишається на місці. Потрібні Wi-Fi та SSH.",
  "Is the analyzer on {0} already? ": "Аналізатор уже встановлено на {0}? ",
  "Ports": "Порти",
  "All rooms": "Усі приміщення",
  "No room": "Без приміщення",
  "Nothing found for {0}.": "За запитом «{0}» нічого не знайдено.",
  "No devices here.": "Тут немає пристроїв.",
  "Show all devices": "Показати всі пристрої",
  "Overview": "Огляд",
  "Network cards": "Мережеві карти",
  "Ports and addresses": "Порти й адреси",
  "Recorded": "Записано",
  "Save the map": "Зберегти карту",
  "Uplink group": "Група виходу в інтернет",
  "Search devices, addresses, rooms": "Пошук: пристрій, адреса, приміщення",
  // taking back, not set up
  "It is back.": "Повернуто.",
  "Undo": "Скасувати",
  "{0} was deleted.": "Видалено: {0}.",
  "The analyzer is not set up yet": "Аналізатор ще не налаштовано",
  "Not set up yet": "Ще не налаштовано",
  "Set it up": "Налаштувати",
  "You can already add devices by hand and draw your map. To identify devices, finish setting up the Ethernet port of this Mac.": "Ви вже можете додавати пристрої вручну й складати карту. Щоб розпізнавати пристрої, завершіть налаштування порту Ethernet цього Mac.",
  "You can already add devices by hand and draw your map. To identify devices, set up this Mac or a Raspberry Pi.": "Ви вже можете додавати пристрої вручну й складати карту. Щоб розпізнавати пристрої, налаштуйте цей Mac або Raspberry Pi.",
  "Daily copies": "Щоденні копії",
  "Once a day Jackfield keeps a copy of all networks. Bringing one back adds it under its name and the date. Nothing you have now is replaced.": "Раз на день Jackfield зберігає копію всіх мереж. Повернута мережа додається з назвою та датою. Те, що є зараз, не замінюється.",
  "Copy from": "Копія за",
  "Bring back": "Повернути",
  "There is no copy yet.": "Копій ще немає.",
  "The network was added next to the others and is open now.": "Мережу додано до інших і відкрито.",
};
// What the server says, mostly when something is not possible.
const SERVER = {
  "Choose between 1 and 500 devices.": "Виберіть від 1 до 500 пристроїв.",
  "One of these devices does not exist anymore.": "Одного з цих пристроїв уже немає.",
  "Only the room, the type and the connection can be changed for several devices.": "Для кількох пристроїв можна змінити лише приміщення, тип і з’єднання.",
  "It is too late to undo this. Setup can bring a network back from a daily copy.": "Скасувати вже запізно. У налаштуваннях можна повернути мережу зі щоденної копії.",
  "This cannot be undone, because the device was identified again in the meantime.": "Скасувати не можна, бо пристрій тим часом розпізнано знову.",
  "The network of this device does not exist anymore.": "Мережі цього пристрою вже немає.",
  "There is no copy of that day.": "Копії за цей день немає.",
  "Tailscale is not installed on this Mac.": "Tailscale не встановлено на цьому Mac.", "Tailscale is not connected. Open it and sign in.": "Tailscale не під’єднано. Відкрийте його та увійдіть.", "The name of this Mac in Tailscale has changed. Turn sharing off and on again.": "Ім’я цього Mac у Tailscale змінилося. Вимкніть спільний доступ і ввімкніть знову.",
  "Tailscale already shares something else on port 8790 of this Mac.": "Tailscale уже надає доступ до чогось іншого на порту 8790 цього Mac.", "Tailscale needs your permission first. Open the link below, allow it, and turn sharing on again.": "Спершу Tailscale потребує вашого дозволу. Відкрийте посилання нижче, надайте дозвіл і ввімкніть доступ ще раз.",
  "Tailscale could not share the dashboard: {0}": "Tailscale не вдалося надати доступ до панелі: {0}", "Another program uses the port that sharing needs. Close it and start Jackfield again.": "Порт, потрібний для спільного доступу, зайнятий іншою програмою. Закрийте її та запустіть Jackfield знову.",
  "Turn sharing on first.": "Спершу ввімкніть спільний доступ.", "There is no valid code. Get a new one on the Mac, in Setup.": "Немає дійсного коду. Отримайте новий на Mac у «Налаштуваннях».", "This code is not right.": "Код неправильний.", "This device is not paired.": "Цей пристрій не додано.", "This can only be done on the Mac itself.": "Це можна зробити лише на самому Mac.",
  "No Ethernet port was found on this Mac. Plug in a USB-Ethernet adapter.": "На цьому Mac не знайдено порту Ethernet. Під’єднайте адаптер USB-Ethernet.", "This Mac has no other connection than its Ethernet port. Connect it by Wi-Fi or through a second port first.": "Цей Mac не має іншого з’єднання, крім порту Ethernet. Спершу під’єднайте його до Wi-Fi або через другий порт.",
  "Another program is using the Ethernet port through Jackfield.": "Порт Ethernet уже використовує інша програма через Jackfield.", "The Ethernet port of this Mac is not set up yet. Do it in Setup.": "Порт Ethernet цього Mac ще не налаштовано. Зробіть це в налаштуваннях.", "macOS did not hand over the Ethernet port.": "macOS не передала порт Ethernet.",
  "The Ethernet port is gone. The adapter may have been unplugged.": "Порт Ethernet зник. Можливо, адаптер від’єднали.", "Unknown probe.": "Невідомий аналізатор.",
  "The password dialog was cancelled, so nothing was changed.": "Вікно з паролем закрито, тож нічого не змінено.", "The direct connection is ready.": "Пряме під’єднання готове.", "Removed. The Ethernet port of this computer is back in normal use.": "Видалено. Порт Ethernet цього комп’ютера знову працює у звичайному режимі.", "The direct connection needs systemd and iproute2.": "Для прямого під’єднання потрібні systemd та iproute2.", "This needs systemd.": "Для цього потрібен systemd.", "The direct connection needs Python 3.11 or newer as /usr/bin/python3.": "Для прямого під’єднання потрібен Python 3.11 або новіший як /usr/bin/python3.",
  "Linux could not ask for the administrator password. In the folder of Jackfield, run in a terminal: sudo agent/install-linux.sh": "Linux не зміг запитати пароль адміністратора. Виконайте в терміналі, у папці Jackfield: sudo agent/install-linux.sh",
  "Removed. The Ethernet port of this Mac is back in normal use.": "Видалено. Порт Ethernet цього Mac знову працює у звичайному режимі.",
  "Apple's Command Line Tools are needed. Install them with: xcode-select --install": "Потрібні Command Line Tools від Apple. Встановіть їх командою: xcode-select --install", "The service for the Ethernet port did not start.": "Служба для порту Ethernet не запустилася.",
  "The list of vendors was downloaded.": "Список виробників завантажено.", "The list of vendors could not be downloaded. Devices are identified without their vendor until you set this up again.": "Не вдалося завантажити список виробників. Пристрої розпізнаватимуться без виробника, доки ви не повторите налаштування.",
  "{0} Mb/s full duplex": "{0} Мбіт/с, повний дуплекс", "{0} Mb/s half duplex": "{0} Мбіт/с, напівдуплекс",
  "The SSH host may hold letters, digits and . _ @ : - only.": "Адреса SSH може містити лише літери, цифри та . _ @ : -", "Unknown provider.": "Невідомий постачальник.", "Unknown language.": "Невідома мова.", "Unknown color.": "Невідомий колір.", "The provider address must start with http:// or https://.": "Адреса постачальника має починатися з http:// або https://.", "No model list from {0}: {1}": "Не вдалося отримати список моделей від {0}: {1}", "The analyzer is not connected.": "Аналізатор не під’єднано.",
  "The model did not answer with JSON.": "Відповідь моделі не у форматі JSON.", "The model answered with broken JSON.": "Модель повернула пошкоджений JSON.", "The model gave no name.": "Модель не вказала назви.", "The model gave an empty answer.": "Модель дала порожню відповідь.", "Claude Code was not found on this Mac.": "Claude Code не знайдено на цьому Mac.", "Claude did not answer within 3 minutes.": "Claude не відповів протягом 3 хвилин.", "Claude Code gave no answer.": "Claude Code не дав відповіді.", "Claude Code reported an error.": "Claude Code повідомив про помилку.", "The address must start with https:// or http://.": "Адреса має починатися з https:// або http://.", "No answer from {0}: {1}": "Немає відповіді від {0}: {1}", "Add an Anthropic API key in Setup.": "Додайте ключ API Anthropic у налаштуваннях.", "Choose a model in Setup.": "Виберіть модель у налаштуваннях.", "The provider's answer had an unexpected form.": "Відповідь постачальника має неочікуваний вигляд.",
  "That does not look like an API key.": "Це не схоже на ключ API.", "The Keychain did not accept the key.": "«В’язка ключів» не прийняла ключ.", "The AI is still answering.": "ШІ ще відповідає.", "There is no open question.": "Немає запитання без відповіді.",
  "All {0} ports of {1} are in use.": "Усі порти пристрою {1} зайняті ({0}).", "The uplink group is at the top of the map. Connect other devices to it instead.": "Група виходу в інтернет завжди вгорі карти. Під’єднуйте інші пристрої до неї.", "Choose another device of this network.": "Виберіть інший пристрій цієї мережі.", "A device cannot be connected to itself.": "Пристрій не можна з’єднати із самим собою.", "This router is part of that uplink group.": "Цей маршрутизатор належить до цієї групи.", "That port belongs to a different device.": "Цей порт належить іншому пристрою.", "Port {0} of {1} is already connected to {2}. Disconnect it there first.": "Порт {0} пристрою {1} уже з’єднано з {2}. Спершу роз’єднайте його там.", "There is no cable in this port.": "У цьому порту немає кабелю.",
  "The SSH host in Setup is not valid.": "Адреса SSH у налаштуваннях неправильна.", "Unknown action or host.": "Невідома дія або адреса.", "The Pi did not answer in time.": "Pi не відповів вчасно.", "The Pi could not start the service.": "Pi не зміг запустити службу.", "The Pi could not stop the service.": "Pi не зміг зупинити службу.", "The SSH host is not valid.": "Адреса SSH неправильна.", "An installation is already running.": "Встановлення вже триває.", "The connection closed.": "З’єднання закрито.",
  "The agent is not installed on this Pi yet. Install it in Setup.": "Агент ще не встановлено на цьому Pi. Встановіть його в налаштуваннях.", "The program ssh is missing on this Mac. On Windows, add OpenSSH Client under Optional features.": "На цьому Mac немає програми ssh. У Windows додайте «Клієнт OpenSSH» у розділі «Додаткові компоненти».",
  "This Pi is new to your Mac. Run ssh to it once in Terminal and confirm its key.": "Ваш Mac ще не знає цього Pi. Під’єднайтеся до нього один раз через ssh у «Терміналі» й підтвердьте його ключ.", "The Pi refused the sign-in. It needs your SSH key (ssh-copy-id).": "Pi відхилив вхід. Йому потрібен ваш ключ SSH (ssh-copy-id).",
  "no such port": "такого порту немає", "no such device": "такого пристрою немає", "no such connection": "такого під’єднання немає", "no such network": "такої мережі немає", "no such uplink group": "такої групи немає", "not seen in that session": "під час того під’єднання його не помічено", "no such address": "такої адреси немає", "forbidden": "заборонено", "not found": "не знайдено",
  "The port number is a whole number, such as 1. A name such as WAN goes into the label.": "Номер порту – це ціле число, наприклад 1. Назву, як-от WAN, впишіть у мітку.", "Port {0} is already in the list.": "Порт {0} уже є в списку.", "This MAC address is already in the list. Enter the number there.": "Ця MAC-адреса вже є в списку. Впишіть номер там.", "Another device has this MAC address. If both are one device, join them.": "Цю MAC-адресу має інший пристрій. Якщо це один пристрій, об’єднайте їх.", "Every port has a number.": "Кожен порт має номер.", "Enter the port number first.": "Спершу введіть номер порту.", "This is the address of the device itself.": "Це адреса самого пристрою.",
  "Give the network a name.": "Дайте мережі назву.", "There is already a network called {0}.": "Мережа з назвою {0} уже є.", "The file is damaged or was changed by hand.": "Файл пошкоджено або змінено вручну.", "The number of ports must be between 1 and 256.": "Кількість портів має бути від 1 до 256.", "This type is for the uplink group only.": "Цей тип лише для групи виходу в інтернет.", "cannot change {0}": "не можна змінити {0}", "The analyzer recorded this MAC address, so it cannot be changed.": "Цю MAC-адресу записав аналізатор, тому її не можна змінити.", "Another device in this network has this MAC address.": "Інший пристрій у цій мережі має цю MAC-адресу.", "A MAC address has 12 hexadecimal digits, such as 50:c7:bf:12:34:56.": "MAC-адреса складається з 12 шістнадцяткових цифр, наприклад 50:c7:bf:12:34:56.", "That would connect the device to itself.": "Так пристрій був би з’єднаний із самим собою.", "The device it should connect to does not exist.": "Пристрою, з яким його треба з’єднати, не існує.",
  "Choose at least one router.": "Виберіть принаймні один маршрутизатор.", "Give the group a name.": "Дайте групі назву.", "Choose a router of this network.": "Виберіть маршрутизатор цієї мережі.", "{0} is in an uplink group already.": "{0} уже належить до групи.", "This router is not in the uplink group.": "Цей маршрутизатор не належить до групи.", "This is not an IP address.": "Це не IP-адреса.",
  "The PDF export needs Chrome, Edge or Brave on this Mac. Save the map as SVG instead.": "Для збереження у PDF на цьому Mac потрібен Chrome, Edge або Brave. Натомість можна зберегти карту як SVG.", "The browser could not make the PDF. Save the map as SVG instead.": "Браузер не зміг створити PDF. Натомість можна зберегти карту як SVG.", "There is no map to export.": "Немає карти для збереження.",
  "Port {0} of this device already has this MAC address.": "Порт {0} цього пристрою вже має цю MAC-адресу.", "{0} already has this MAC address.": "Пристрій {0} вже має цю MAC-адресу.",
  // reading a router
  "This is the demo. It has no Raspberry Pi and saves no settings.": "Це демонстрація. Вона не має Raspberry Pi і не зберігає налаштувань.",
  "Reading a MikroTik needs a newer Python, for example from python.org.": "Щоб читати MikroTik, потрібен новіший Python, наприклад із python.org.",
  "The router closed the connection.": "Маршрутизатор закрив з’єднання.", "The router sent something unexpected.": "Маршрутизатор надіслав щось неочікуване.", "The router refused the user name or the password.": "Маршрутизатор не прийняв ім’я користувача або пароль.", "The router did not show its lists: {0}": "Маршрутизатор не показав своїх списків: {0}",
  "The Keychain did not accept the password.": "В’язка ключів не прийняла пароль.", "The router does not answer on port 8729 (api-ssl). Turn that service on in the router.": "Маршрутизатор не відповідає на порту 8729 (api-ssl). Увімкніть цю службу в маршрутизаторі.", "The analyzer has no address in the network of this router yet.": "Аналізатор ще не має адреси в мережі цього маршрутизатора.", "Connect the analyzer to this router first.": "Спочатку під’єднайте аналізатор до цього маршрутизатора.",
  "The agent on the Pi is too old for this. Update it in Setup.": "Агент на Pi застарий для цього. Оновіть його в налаштуваннях.", "The analyzer closed the connection.": "Аналізатор закрив з’єднання.", "The encrypted connection to the router failed: {0}": "Не вдалося встановити зашифроване з’єднання з маршрутизатором: {0}", "The router did not answer in time.": "Маршрутизатор не відповів вчасно.",
  "There is no login for this router in the Keychain. Enter it again.": "У В’язці ключів немає входу для цього маршрутизатора. Введіть його ще раз.", "Enter the user name and the password.": "Введіть ім’я користувача та пароль.",
  // the installer
  "Not a valid SSH host.": "Неправильна адреса SSH.", "Removed. The Ethernet port is back in normal use. Findings kept on the Pi: {0}": "Видалено. Порт Ethernet знову працює у звичайному режимі. Дані, що залишилися на Pi: {0}", "Checking {0}": "Перевірка {0}", "This is not a Linux system.": "Це не система Linux.", "systemd and iproute2 are needed (Raspberry Pi OS has both).": "Потрібні systemd та iproute2 (у Raspberry Pi OS вони є).", "Python 3.11 or newer is needed (Raspberry Pi OS 12 or newer).": "Потрібен Python 3.11 або новіший (Raspberry Pi OS 12 або новіша).", "sudo asks for a password. The installer needs a user with passwordless sudo.": "sudo запитує пароль. Для встановлення потрібен користувач із sudo без пароля.", "No Ethernet port was found.": "Порт Ethernet не знайдено.",
  "This SSH connection runs over {0} itself. Connect the Pi by Wi-Fi first, then try again with its Wi-Fi address.": "Це з’єднання SSH іде через сам порт {0}. Спершу під’єднайте Pi до Wi-Fi, а тоді спробуйте ще раз за його адресою Wi-Fi.", "The Pi has no other connection than {0}. Connect it by Wi-Fi first.": "Pi не має іншого з’єднання, крім {0}. Спершу під’єднайте його до Wi-Fi.", "Unexpected port name.": "Неочікувана назва порту.", "Installing for port {0}": "Встановлення для порту {0}", "The agent is running.": "Агент працює.", "The agent did not start.": "Агент не запустився.",
};
const TYPES = { router: "Маршрутизатор", switch: "Комутатор", hub: "Концентратор", "access point": "Точка доступу", modem: "Модем", nas: "Мережеве сховище", server: "Сервер", computer: "Комп’ютер", laptop: "Ноутбук", "control station": "Станція керування", phone: "Телефон", tablet: "Планшет", tv: "Телевізор",
  "media player": "Медіаплеєр", speaker: "Колонка", "game console": "Ігрова консоль", printer: "Принтер", camera: "Камера", "smart home": "Розумний дім", microcontroller: "Мікроконтролер", "voip phone": "VoIP-телефон", "voip gateway": "VoIP-шлюз", ups: "ДБЖ", other: "Інше", unknown: "Невідомо" };
const SHORT = { nas: "NAS", tv: "TV", ups: "UPS", "voip phone": "VoIP phone", "voip gateway": "VoIP gateway" };

export let lang = "en";
try { if (localStorage.lang === "uk") lang = "uk"; } catch { /* kept by the control center as well */ }
export function setLang(to) { lang = to === "uk" ? "uk" : "en"; try { localStorage.lang = lang; } catch { /* as above */ } }
export const locale = () => (lang === "uk" ? "uk-UA" : undefined);
// On a phone or another computer, "this Mac" is not the device in the hand.
const AWAY = [["this", "your"], ["цього", "вашого"], ["цьому", "вашому"], ["цим", "вашим"], ["цей", "ваш"]].flatMap(([a, b]) => [[a, b], [a, b].map((w) => w[0].toUpperCase() + w.slice(1))]);
export const away = typeof location !== "undefined" && location.protocol === "https:";       // here it is always http://localhost
const local = (text) => (away && text.includes("Mac") ? AWAY.reduce((s, [a, b]) => s.replaceAll(`${a} Mac`, `${b} Mac`), text) : text);
// The texts are written for a Mac. On Windows and Linux the computer, its system and its store for passwords have other names.
const system = typeof document !== "undefined" && document.documentElement.dataset.system;
const inApp = typeof document !== "undefined" && document.documentElement.dataset.app === "1";
const WINDOWS = [["./jackfield", "jackfield.cmd"], ["(ssh-copy-id)", "(docs/getting-started.md)"], ["macOS", "Windows"], ["the Keychain of this Mac", "the Credential Manager of this Mac"], ["Keychain", "Credential Manager"],
  ["«В’язка ключів» не прийняла", "«Диспетчер облікових даних» не прийняв"], ["В’язка ключів не прийняла", "Диспетчер облікових даних не прийняв"],
  ["«В’язці ключів»", "«Диспетчері облікових даних»"], ["В’язці ключів", "Диспетчері облікових даних"]];
// Linux has the list of vendors already.
const LINUX = [[" The list of device vendors is downloaded as well.", ""], [" Також буде завантажено список виробників пристроїв.", ""], ["macOS не передала", "Linux не передав"], ["macOS", "Linux"], ["Keychain", "password store"],
  ["«В’язка ключів» не прийняла", "Сховище паролів не прийняло"], ["В’язка ключів не прийняла", "Сховище паролів не прийняло"], ["«В’язці ключів»", "сховищі паролів"], ["В’язці ключів", "сховищі паролів"]];
const names = { windows: WINDOWS, linux: LINUX }[system];
const renamed = (text) => names.reduce((s, [a, b]) => s.replaceAll(a, b), text).replace(/\bMac\b/g, lang === "uk" ? "ПК" : "PC");
const seen = (text) => (names ? renamed(local(text)) : local(text));
const fill = (text, values) => seen(text).replace(/\{(\d)\}/g, (_, n) => values[n]);
export function t(text, ...values) {
  let key = typeof text === "string" ? text : text.reduce((all, part, n) => `${all}{${n - 1}}${part}`);
  if (inApp) key = key.replace("Start it with ./jackfield in its folder.", "Open the app Jackfield again.");
  return fill((lang === "uk" && UK[key]) || key, values);
}
const FORMS = Object.entries(SERVER).filter(([k]) => k.includes("{0}"))
  .map(([k, v]) => [new RegExp("^" + k.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{\d\}/g, "(.+?)") + "$", "s"), v]);
const form = (text) => FORMS.find(([r]) => r.test(text));
export const known = (text) => !!text && text in SERVER;
export function say(text) {
  if (lang !== "uk" || !text) return text && seen(text);
  const plain = SERVER[text] || UK[text], match = !plain && form(text);
  return (plain && seen(plain)) || (match ? fill(match[1], text.match(match[0]).slice(1)) : text);
}
export const typeName = (x) => (lang === "uk" && TYPES[x]) || SHORT[x] || x[0].toUpperCase() + x.slice(1);
// Ukrainian has three forms: 1 порт, 2 порти, 5 портів.
const counted = (one, few, many, single, plural) => (n) => { const a = n % 10, b = n % 100;
  return `${n} ${lang !== "uk" ? (n === 1 ? single : plural) : a === 1 && b !== 11 ? one : a > 1 && a < 5 && (b < 12 || b > 14) ? few : many}`; };
export const devices = counted("пристрій", "пристрої", "пристроїв", "device", "devices"), ports = counted("порт", "порти", "портів", "port", "ports");
export const num = (n) => n.toLocaleString(lang === "uk" ? "uk-UA" : "en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
export const texts = { UK, SERVER, TYPES };
