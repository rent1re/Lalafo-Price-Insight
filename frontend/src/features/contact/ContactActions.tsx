import { useState } from "react";
import { CallIcon, ChatIcon, ShareIcon } from "../../shared/ui/icons";

// «Позвонить», «Написать» and «Поделиться» where a classified site has them. The prototype keeps
// no phone numbers and has no chat, so the first two only say so; sharing is real: the system
// share sheet on a phone, otherwise the link is copied.
const STUB = "Прототип: звонки и сообщения появятся в рабочей версии";

export function ContactActions({ title }: { title: string }) {
  const [note, setNote] = useState("");
  const stub = () =>
    setNote(
      "Прототип: звонки и сообщения появятся в рабочей версии. Телефоны продавцов мы не храним.",
    );
  const share = async () => {
    const url = location.href;
    try {
      if (navigator.share) {
        await navigator.share({ title, url });
        return;
      }
      await navigator.clipboard.writeText(url);
      setNote("Ссылка скопирована.");
    } catch (e) {
      if ((e as Error).name !== "AbortError")
        setNote("Не удалось поделиться. Скопируйте адрес из строки браузера.");
    }
  };
  return (
    <div className="contact">
      <div className="contact__buttons">
        <button type="button" onClick={stub} title={STUB}>
          <CallIcon size={18} /> Позвонить
        </button>
        <button
          type="button"
          className="button--secondary"
          onClick={stub}
          title={STUB}
        >
          <ChatIcon size={18} /> Написать
        </button>
        <button
          type="button"
          className="button--secondary contact__share"
          onClick={share}
          aria-label="Поделиться"
          title="Поделиться"
        >
          <ShareIcon size={18} />
        </button>
      </div>
      <small className="contact__note" role="status">
        {note || "Прототип: кнопки связи — заглушки."}
      </small>
    </div>
  );
}
