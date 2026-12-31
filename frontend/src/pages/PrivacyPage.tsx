// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import type { ReactNode } from 'react';
import { useUILanguage, type UILanguage } from '../hooks/useLanguage';

type Section = {
  heading: string;
  body: ReactNode;
};

type PrivacyContent = {
  title: string;
  lastUpdated: string;
  sections: Section[];
};

const PRIVACY_EN: PrivacyContent = {
  title: 'Privacy Policy',
  lastUpdated: 'Last updated: December 31, 2026',
  sections: [
    {
      heading: '1. Where Your Content Is',
      body: (
        <>
          <p>
            Morning Star Praise runs on the computer it was installed on. It has no accounts and no
            sign-in, and it sends nothing to its developers. The lyrics, titles, scores, recordings
            and pictures you give it stay on that computer, except as described in section 3.
          </p>
          <p>
            Pages open in your browser. The browser keeps what you type and the files you choose, so
            that they are still there when you change pages, and it keeps your settings. The app sets
            no cookies and contains no analytics.
          </p>
        </>
      ),
    },
    {
      heading: '2. What the App Does With It',
      body: (
        <ul className="list-disc pl-6 space-y-2">
          <li>
            <strong className="text-white">Making slides and videos</strong> — Your content is used to make PowerPoint files and videos, to translate lyrics, and to read scores and pictures.
          </li>
          <li>
            <strong className="text-white">Songs Library</strong> — If the person who set up the app connected a PostgreSQL database, every finished file is listed there with the lyrics and settings it was made from, so that you can reopen it. Without a database there is no Songs Library. That database can be on another computer: the entries, and the lyrics and settings recorded in them, then live on that computer rather than this one.
          </li>
        </ul>
      ),
    },
    {
      heading: '3. When Something Leaves This Computer',
      body: (
        <>
          <p>
            These features can use the internet:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <strong className="text-white">AI features</strong> — Translation, reading scores and pictures, and reading text from videos use a model in Ollama unless a cloud provider is chosen, in Settings or in the configuration file. Ollama normally runs on this computer too, but it can be set to another address, and models with “cloud” in their name run on Ollama’s servers. With a cloud provider, the pictures or lyrics of these features, with the title and author for a translation, are sent to it: OpenAI, Anthropic, Google (Gemini), MiniMax, Alibaba (Qwen) or Zhipu (GLM). With Gemini for pictures, backgrounds you upload and pictures from YouTube videos can also be sent to be adjusted. The terms of that provider apply.
            </li>
            <li>
              <strong className="text-white">YouTube</strong> — When you enter an address, the app gets the title and the subtitles or the video from YouTube. It uses no YouTube account.
            </li>
            <li>
              <strong className="text-white">Downloads</strong> — Videos use a font from Google Fonts. Speech recognition and music recognition download their models the first time, and making a video can download a browser for it. These downloads do not contain your content.
            </li>
          </ul>
        </>
      ),
    },
    {
      heading: '4. How Long Files Are Kept',
      body: (
        <>
          <p>
            The app deletes old files when it starts, not while it is running:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <strong className="text-white">Finished slides and videos</strong> — Deleted when they are more than one hour old, unless they are in the Songs Library or belong to a video you have not cleared from the video page. Download what you want to keep.
            </li>
            <li>
              <strong className="text-white">Uploaded scores and pictures</strong> — Deleted when they are more than one week old, unless a song in the Songs Library needs them. All of them are kept while there is a recording that was not cleared (see below). Files left by an interrupted task are deleted after one hour.
            </li>
            <li>
              <strong className="text-white">Recordings</strong> — Analyzing a recording keeps a copy of it. “Clear current content” on the video page deletes that copy and the video made from it, unless the video is in the Songs Library. Copies from a closed tab stay until someone deletes the files on the computer. After you update an entry in the Songs Library, its previous files are no longer listed and may be cleaned up at a later start.
            </li>
            <li>
              <strong className="text-white">Backgrounds you add, and slides made by an AI agent</strong> — Kept until someone deletes the files on the computer.
            </li>
            <li>
              <strong className="text-white">Songs Library</strong> — Kept until you delete the entry. Its files are then treated like the others. If the library cannot be read when the app starts, nothing is deleted.
            </li>
            <li>
              <strong className="text-white">In the browser</strong> — “Clear current content” empties a page. What you typed is gone when you close the tab. Files you chose and your settings stay until you clear them or the data of this site in your browser.
            </li>
          </ul>
          <p>
            After an update, files made by an earlier version can be removed by this same startup cleanup, and are then no longer listed or downloadable.
          </p>
        </>
      ),
    },
    {
      heading: '5. Who Can Open the App',
      body: (
        <p>
          The app has no password. As installed, it can be opened only from the same computer. The
          person who set it up can share it on the network. Then everyone who can reach that address
          can use it and see the Songs Library.
        </p>
      ),
    },
    {
      heading: '6. Getting and Deleting Your Data',
      body: (
        <p>
          Your songs can be downloaded as .pptx or .mp4 files. You can delete entries in the Songs
          Library, clear each page, and delete the files in the app’s folder yourself.
        </p>
      ),
    },
    {
      heading: "7. Children's Privacy",
      body: (
        <p>
          The Service is not directed at children under 13. We do not knowingly collect personal
          information from children.
        </p>
      ),
    },
    {
      heading: '8. Changes to This Policy',
      body: (
        <p>
          We may update this Privacy Policy from time to time. Changes will be posted on this page
          with an updated "Last updated" date.
        </p>
      ),
    },
  ],
};

const PRIVACY_ZH: PrivacyContent = {
  title: '隐私政策',
  lastUpdated: '最后更新：2026 年 12 月 31 日',
  sections: [
    {
      heading: '1. 您的内容在哪里',
      body: (
        <>
          <p>
            晨星赞美在安装它的那台电脑上运行，没有账户，不需要登录，也不会向开发者发送任何内容。
            您提供的歌词、标题、乐谱、录音和图片都留在那台电脑上，第 3 节所说的情形除外。
          </p>
          <p>
            页面在您的浏览器里打开。浏览器会保存您输入的文字和选择的文件，换页后它们还在，
            也会保存您的设置。本应用不使用 Cookie，也没有任何分析统计工具。
          </p>
        </>
      ),
    },
    {
      heading: '2. 应用怎样使用这些内容',
      body: (
        <ul className="list-disc pl-6 space-y-2">
          <li>
            <strong className="text-white">制作幻灯片和视频</strong> — 用您的内容生成 PowerPoint 文件和视频、翻译歌词、识别乐谱和图片。
          </li>
          <li>
            <strong className="text-white">诗歌库</strong> — 如果安装者连接了 PostgreSQL 数据库，每个做好的文件都会连同所用的歌词和设置记录在里面，方便您重新打开。没有数据库就没有诗歌库。这个数据库可以放在另一台电脑上：那时记录（以及其中保存的歌词和设置）就在那台电脑上，而不在这台电脑上。
          </li>
        </ul>
      ),
    },
    {
      heading: '3. 哪些情况下内容会离开这台电脑',
      body: (
        <>
          <p>
            以下功能可能会使用网络：
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <strong className="text-white">AI 功能</strong> — 翻译、识别乐谱和图片、读取视频里的文字，默认使用 Ollama 里的模型，除非在设置页或配置文件里选择了云端服务商。Ollama 通常也在这台电脑上运行，但可以设为别的地址；名称里带有“cloud”的模型在 Ollama 的服务器上运行。选择云端服务商后，这些功能用到的图片或歌词（翻译时还有标题和作者）会发送给它：OpenAI、Anthropic、Google（Gemini）、MiniMax、阿里巴巴（Qwen）或智谱（GLM）。如果用 Gemini 处理图片，您上传的背景图和 YouTube 视频里的画面也可能会发送过去作调整。此时适用该服务商的条款。
            </li>
            <li>
              <strong className="text-white">YouTube</strong> — 您输入网址后，应用会从 YouTube 获取标题，以及字幕或视频。不会使用任何 YouTube 账户。
            </li>
            <li>
              <strong className="text-white">下载</strong> — 视频使用 Google Fonts 的一种字体。语音识别和乐谱识别第一次使用时会下载模型，制作视频时可能会下载所需的浏览器。这些下载不包含您的内容。
            </li>
          </ul>
        </>
      ),
    },
    {
      heading: '4. 文件保留多久',
      body: (
        <>
          <p>
            应用在启动时删除旧文件，运行期间不会删除：
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <strong className="text-white">做好的幻灯片和视频</strong> — 超过一小时就会删除，除非它们在诗歌库里，或属于视频页上还没有清除的视频。想保留的文件请先下载。
            </li>
            <li>
              <strong className="text-white">上传的乐谱和图片</strong> — 超过一周就会删除，除非诗歌库里的诗歌还需要它们。只要还有没清除的录音（见下一条），这些文件就全部保留。任务中断时留下的文件，超过一小时就会删除。
            </li>
            <li>
              <strong className="text-white">录音</strong> — 分析录音时会保存一份副本。在视频页点击“清除当前内容”，会删除这份副本和用它制作的视频，除非视频在诗歌库里。关闭标签页后留下的副本会一直保留，直到有人在电脑上删除这些文件。在诗歌库中更新某首诗歌后，它先前的文件不再列出，并可能在之后的一次启动时被清理。
            </li>
            <li>
              <strong className="text-white">您添加的背景，以及 AI 代理制作的幻灯片</strong> — 一直保留，直到有人在电脑上删除这些文件。
            </li>
            <li>
              <strong className="text-white">诗歌库</strong> — 保留到您删除那条记录为止，之后它的文件按上面的规则处理。如果应用启动时读不到诗歌库，就什么都不删除。
            </li>
            <li>
              <strong className="text-white">浏览器里的内容</strong> — “清除当前内容”会清空一个页面。关闭标签页后，您输入的文字就没有了。选择的文件和设置会一直保留，直到您清除它们，或在浏览器里清除本网站的数据。
            </li>
          </ul>
          <p>
            更新之后，旧版本生成的文件可能同样被启动时的清理删除，之后便不再列出，也无法下载。
          </p>
        </>
      ),
    },
    {
      heading: '5. 谁可以打开本应用',
      body: (
        <p>
          本应用没有密码。安装后默认只能在同一台电脑上打开。安装者可以把它共享到网络上，
          这时能访问那个地址的人都可以使用它，也能看到诗歌库。
        </p>
      ),
    },
    {
      heading: '6. 取得和删除您的数据',
      body: (
        <p>
          您的诗歌可以下载为 .pptx 或 .mp4 文件。您可以删除诗歌库里的记录、清除各个页面的内容，
          也可以自己删除应用文件夹里的文件。
        </p>
      ),
    },
    {
      heading: '7. 儿童隐私',
      body: (
        <p>
          本服务不面向 13 岁以下儿童。我们不会在知情的情况下收集儿童的个人信息。
        </p>
      ),
    },
    {
      heading: '8. 本政策的变更',
      body: (
        <p>
          我们可能会不时更新本隐私政策，更新后的版本将连同新的"最后更新"日期一起
          发布在本页面上。
        </p>
      ),
    },
  ],
};

const CONTENT: Record<UILanguage, PrivacyContent> = { zh: PRIVACY_ZH, en: PRIVACY_EN };

export default function PrivacyPage() {
  const [uiLanguage] = useUILanguage();
  const content = CONTENT[uiLanguage];
  return (
    <div className="max-w-3xl mx-auto space-y-8 text-slate-300 text-sm leading-relaxed">
      <h1 className="text-2xl font-bold text-white">{content.title}</h1>
      <p className="text-slate-400">{content.lastUpdated}</p>
      {content.sections.map((section, i) => (
        <section key={i} className="space-y-3">
          <h2 className="text-lg font-semibold text-white">{section.heading}</h2>
          {section.body}
        </section>
      ))}
    </div>
  );
}
