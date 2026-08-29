import { useRef } from "react";
import type { ClipboardEvent, KeyboardEvent } from "react";

const OTP_LENGTH = 6;

type OtpCodeInputProps = {
  autoFocus?: boolean;
  idPrefix: string;
  value: string;
  onChange: (value: string) => void;
};

export default function OtpCodeInput({ autoFocus = false, idPrefix, value, onChange }: OtpCodeInputProps) {
  const inputRefs = useRef<Array<HTMLInputElement | null>>([]);
  const digits = Array.from({ length: OTP_LENGTH }, (_item, index) => value[index] ?? "");

  function focusDigit(index: number) {
    window.requestAnimationFrame(() => {
      inputRefs.current[index]?.focus();
      inputRefs.current[index]?.select();
    });
  }

  function emitDigits(nextDigits: string[]) {
    onChange(nextDigits.join("").slice(0, OTP_LENGTH));
  }

  function fillDigitsFrom(index: number, rawValue: string) {
    const numericValue = rawValue.replace(/\D/g, "").slice(0, OTP_LENGTH - index);
    if (!numericValue) {
      return;
    }

    const nextDigits = [...digits];
    numericValue.split("").forEach((digit, offset) => {
      nextDigits[index + offset] = digit;
    });
    emitDigits(nextDigits);
    focusDigit(Math.min(index + numericValue.length, OTP_LENGTH - 1));
  }

  function handleChange(index: number, rawValue: string) {
    if (rawValue.length > 1) {
      fillDigitsFrom(index, rawValue);
      return;
    }

    const digit = rawValue.replace(/\D/g, "");
    const nextDigits = [...digits];
    nextDigits[index] = digit;
    emitDigits(nextDigits);

    if (digit && index < OTP_LENGTH - 1) {
      focusDigit(index + 1);
    }
  }

  function handleKeyDown(index: number, event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Backspace" && !digits[index] && index > 0) {
      focusDigit(index - 1);
      return;
    }
    if (event.key === "ArrowLeft" && index > 0) {
      event.preventDefault();
      focusDigit(index - 1);
      return;
    }
    if (event.key === "ArrowRight" && index < OTP_LENGTH - 1) {
      event.preventDefault();
      focusDigit(index + 1);
    }
  }

  function handlePaste(index: number, event: ClipboardEvent<HTMLInputElement>) {
    event.preventDefault();
    fillDigitsFrom(index, event.clipboardData.getData("text"));
  }

  return (
    <div className="otp-code-input" aria-label="Kode OTP 6 digit">
      {digits.map((digit, index) => (
        <input
          key={`${idPrefix}-${index}`}
          ref={(node) => {
            inputRefs.current[index] = node;
          }}
          aria-label={`Digit OTP ${index + 1}`}
          autoComplete={index === 0 ? "one-time-code" : "off"}
          autoFocus={autoFocus && index === 0}
          className="otp-code-digit"
          id={`${idPrefix}-${index + 1}`}
          inputMode="numeric"
          maxLength={1}
          pattern="[0-9]*"
          type="text"
          value={digit}
          onChange={(event) => handleChange(index, event.target.value)}
          onKeyDown={(event) => handleKeyDown(index, event)}
          onPaste={(event) => handlePaste(index, event)}
        />
      ))}
    </div>
  );
}
