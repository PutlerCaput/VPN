// Which app to suggest for the visitor's device, where to get it and how to add
// the subscription link in it. Only Hiddify is offered: it matches the panel on
// the server, so the subscription carries the routing rules already and the steps
// are the same on every system. The install link is the developer's own page;
// tests/test_connect_screen.py pins it against the bot (services/connection_guide.py)
// and the Mini App so a typo cannot send a buyer of a security product to a look-alike.

export type Platform = "android" | "ios" | "windows" | "macos" | "linux";

export const PLATFORMS: Platform[] = ["android", "ios", "windows", "macos", "linux"];

export const PLATFORM_LABEL: Record<Platform, string> = {
  android: "Android",
  ios: "iPhone или iPad",
  windows: "Windows",
  macos: "macOS",
  linux: "Linux",
};

export interface ClientApp {
  key: string;
  name: string;
  /** The developer's own download page. */
  install: string;
  /** Step 2 is "copy the link": it sits above the steps as a button. */
  steps: string[];
  note?: string;
  /** Russian sites straight through the visitor's provider, in the app's own settings. */
  direct: string[];
}

/** For a link that is one server, not a subscription. */
export const SINGLE_LINK_STEPS =
  "Это ссылка на один сервер, а не подписка. Установите Hiddify кнопкой ниже, скопируйте ссылку и добавьте её из буфера обмена: «Профили» → «+» → импорт из буфера обмена. Затем выберите сервер и подключитесь.";

const APPLE_NOTE =
  "ℹ️ Если Hiddify нет в вашем магазине приложений, установите его со страницы разработчика: hiddify.com. Если не получается, напишите в поддержку бота.";

// Russian sites past the server. Hiddify applies the rule from the subscription
// by itself, with no wording that suggests bypassing restrictions.
export const DIRECT_INTRO =
  "Банки, Госуслуги, маркетплейсы и другие российские сайты будут открываться напрямую, через вашего обычного провайдера, а остальные — через сервер. Так российские сайты работают быстрее, а те, что не пускают зарубежные адреса, открываются как обычно. Шифрование сервиса на прямые соединения не действует.";

export const DIRECT_CHECK =
  "Проверка: на странице yandex.ru/internet должен быть ваш обычный адрес, а на ifconfig.me — адрес сервера.";

export const AUTO_DIRECT_APPS = ["hiddify"];

export const AUTO_DIRECT_NOTE =
  "🇷🇺 Российские сайты Hiddify открывает напрямую сам: правила приходят вместе с подпиской, настраивать ничего не нужно.";

export const AUTO_DIRECT_STEPS = [
  "Ничего настраивать не нужно: правила приходят вместе с подпиской.",
  "Если подписку добавили раньше, обновите её: профиль → «Обновить» и выберите сервер заново.",
  "Чтобы и российские сайты шли через сервер, отключите в Hiddify режим разделения трафика по регионам.",
];

const HIDDIFY_STEPS = [
  "Скопируйте ссылку кнопкой выше.",
  "В Hiddify откройте «Профили» и добавьте новый профиль: нажмите «+», выберите «Импорт из ссылки» или «Добавить из буфера обмена» и вставьте ссылку.",
  "Выберите добавленный профиль и включите подключение переключателем.",
  "Когда система спросит, разрешите создать защищённое соединение.",
];

// Our own Android client; its routing is built in, not in the subscription.
const CYBERDEFENCY_STEPS = [
  "Скопируйте ссылку кнопкой выше.",
  "В приложении вставьте ссылку подписки и нажмите «Проверить и загрузить».",
  "Нажмите «Подключиться» и разрешите системе создать защищённое соединение.",
];

const CYBERDEFENCY_DIRECT = [
  "Ничего настраивать не нужно: российские сайты и приложения открываются напрямую сами.",
  "Чтобы и российские сайты шли через сервер, отключите в Cyberdefency разделение трафика по регионам.",
  "Проверка: на yandex.ru/internet — ваш обычный адрес, на ifconfig.me — адрес сервера.",
];

export const APPS: Record<Platform, ClientApp[]> = {
  android: [
    {
      key: "cyberdefency",
      name: "Cyberdefency",
      install: "https://github.com/PutlerCaput/VPN/releases/latest",
      steps: [
        "Установите Cyberdefency кнопкой ниже: возьмите APK для Android из раздела Releases.",
        ...CYBERDEFENCY_STEPS,
      ],
      direct: CYBERDEFENCY_DIRECT,
    },
    {
      key: "hiddify",
      name: "Hiddify",
      install: "https://github.com/hiddify/hiddify-app/releases",
      steps: [
        "Установите Hiddify кнопкой ниже: это официальная страница на GitHub.",
        ...HIDDIFY_STEPS,
      ],
      direct: AUTO_DIRECT_STEPS,
    },
  ],
  ios: [
    {
      key: "hiddify",
      name: "Hiddify",
      install: "https://hiddify.com",
      steps: [
        "Установите Hiddify кнопкой ниже (страница разработчика) или из вашего магазина приложений, если приложение там доступно.",
        ...HIDDIFY_STEPS,
      ],
      note: APPLE_NOTE,
      direct: AUTO_DIRECT_STEPS,
    },
  ],
  windows: [
    {
      key: "hiddify",
      name: "Hiddify",
      install: "https://github.com/hiddify/hiddify-app/releases",
      steps: [
        "Установите Hiddify кнопкой ниже: это официальная страница на GitHub.",
        ...HIDDIFY_STEPS,
      ],
      direct: AUTO_DIRECT_STEPS,
    },
  ],
  macos: [
    {
      key: "hiddify",
      name: "Hiddify",
      install: "https://github.com/hiddify/hiddify-app/releases",
      steps: [
        "Установите Hiddify кнопкой ниже: это официальная страница на GitHub.",
        ...HIDDIFY_STEPS,
      ],
      direct: AUTO_DIRECT_STEPS,
    },
  ],
  linux: [
    {
      key: "hiddify",
      name: "Hiddify",
      install: "https://github.com/hiddify/hiddify-app/releases",
      steps: [
        "Установите Hiddify кнопкой ниже: это официальная страница на GitHub.",
        ...HIDDIFY_STEPS,
      ],
      direct: AUTO_DIRECT_STEPS,
    },
  ],
};

/** iPadOS reports a desktop Safari user agent, so touch points tell it apart. */
export function detectPlatform(
  ua: string = navigator.userAgent,
  maxTouchPoints: number = navigator.maxTouchPoints,
): Platform {
  if (/iPhone|iPad|iPod/i.test(ua)) return "ios";
  if (/Macintosh/i.test(ua) && maxTouchPoints > 1) return "ios";
  if (/Android/i.test(ua)) return "android"; // its user agent also says Linux
  if (/Macintosh|Mac OS X/i.test(ua)) return "macos";
  if (/Linux|X11/i.test(ua) && !/CrOS/i.test(ua)) return "linux";
  // Windows, and the default for anything unknown: the chips switch it.
  return "windows";
}
