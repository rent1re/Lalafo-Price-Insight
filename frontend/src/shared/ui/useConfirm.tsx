import { useCallback, useEffect, useRef, useState } from "react";

type Ask = { title: string; text?: string; action: string };

// A confirmation in the site's style instead of the browser's confirm().
// <dialog> with showModal() gives the focus trap, Esc to cancel and the backdrop for free.
export function useConfirm() {
  const [ask, setAsk] = useState<Ask | null>(null);
  const resolver = useRef<(ok: boolean) => void>(undefined);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (ask && dialog.current && !dialog.current.open)
      dialog.current.showModal();
  }, [ask]);
  const close = (ok: boolean) => {
    dialog.current?.close();
    setAsk(null);
    resolver.current?.(ok);
    resolver.current = undefined;
  };
  const confirm = useCallback(
    (next: Ask) =>
      new Promise<boolean>((resolve) => {
        resolver.current = resolve;
        setAsk(next);
      }),
    [],
  );
  const element = ask && (
    <dialog
      ref={dialog}
      className="confirm"
      aria-labelledby="confirm-title"
      onCancel={(e) => {
        e.preventDefault(); // Esc
        close(false);
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) close(false); // click on the backdrop
      }}
    >
      <h2 id="confirm-title">{ask.title}</h2>
      {ask.text && <p>{ask.text}</p>}
      <div className="confirm__actions">
        {/* Cancel gets the focus: Enter by accident does not delete anything. */}
        <button
          type="button"
          className="button--secondary"
          autoFocus
          onClick={() => close(false)}
        >
          Отмена
        </button>
        <button
          type="button"
          className="button--danger-solid"
          onClick={() => close(true)}
        >
          {ask.action}
        </button>
      </div>
    </dialog>
  );
  return [confirm, element] as const;
}

export const deleteListing = (title: string) => ({
  title: `Удалить «${title}»?`,
  text: "Объявление исчезнет из ленты. Это действие нельзя отменить.",
  action: "Удалить",
});
