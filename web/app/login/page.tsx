import type { Metadata } from "next";
import AuthForm from "@/components/account/AuthForm";

export const metadata: Metadata = { title: "Sign in", robots: { index: false, follow: false } };

export default function Login() {
  return (
    <>
      <h1>Sign in</h1>
      <p className="sub">Sign in to your Growth Atlas account.</p>
      <AuthForm mode="login" />
    </>
  );
}
