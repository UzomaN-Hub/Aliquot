import { describe, expect, it } from "vitest";

import { telLink, whatsappLink } from "./whatsapp";

describe("WhatsApp click to chat (decision 061)", () => {
  it("opens a chat with the number and the message typed in", () => {
    expect(whatsappLink("2348031234567", "Hello Ada, results: https://x.example/r#t")).toBe(
      "https://wa.me/2348031234567?text=Hello%20Ada%2C%20results%3A%20https%3A%2F%2Fx.example%2Fr%23t",
    );
  });

  it("no country code, no link: a local 0803… number can't be addressed", () => {
    expect(whatsappLink("08031234567", "x")).toBeNull();
    expect(whatsappLink(null, "x")).toBeNull();
  });

  it("calls with the + in front", () => {
    expect(telLink("2348031234567")).toBe("tel:+2348031234567");
    expect(telLink("12")).toBeNull();
  });
});
