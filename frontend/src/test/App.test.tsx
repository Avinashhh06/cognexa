import React from "react";
import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import App from "../App";

describe("COGNEXA App Routing, Auth Guard & Form Validation", () => {
  it("redirects unauthenticated user to login screen", async () => {
    window.history.pushState({}, "", "/student");
    render(<App />);
    expect(await screen.findByRole("heading", { name: /COGNEXA/i })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Sign In/i })).toBeInTheDocument();
  });

  it("validates empty login form submission", async () => {
    window.history.pushState({}, "", "/login");
    render(<App />);
    const submitBtn = await screen.findByRole("button", { name: /Sign In/i });
    fireEvent.click(submitBtn);
    expect(await screen.findByText(/Enter a valid email address/i)).toBeInTheDocument();
    expect(await screen.findByText(/Password is required/i)).toBeInTheDocument();
  });

  it("renders register page and validates password policy", async () => {
    window.history.pushState({}, "", "/register");
    render(<App />);
    expect(await screen.findByRole("heading", { name: /Create COGNEXA Account/i })).toBeInTheDocument();
    fireEvent.input(screen.getByLabelText(/Full Name/i), { target: { value: "Ada Lovelace" } });
    fireEvent.input(screen.getByLabelText(/Email/i), { target: { value: "ada@school.edu" } });
    fireEvent.input(screen.getByLabelText(/Password/i), { target: { value: "short" } });
    fireEvent.click(screen.getByRole("button", { name: /Create Account/i }));
    expect(await screen.findByText(/Password must be at least 10 characters/i)).toBeInTheDocument();
  });
});
