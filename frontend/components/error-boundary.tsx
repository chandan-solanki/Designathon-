"use client";

import { Component, type ReactNode } from "react";

import { ErrorState } from "@/components/ui/error-state";

interface ErrorBoundaryProps {
  children: ReactNode;
  fallback?: ReactNode;
  // Bumping this (e.g. a message id) lets the boundary recover automatically
  // once the content that crashed it is gone, instead of staying stuck.
  resetKey?: string | number;
}

interface ErrorBoundaryState {
  error: Error | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidUpdate(prevProps: ErrorBoundaryProps) {
    if (this.state.error && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ error: null });
    }
  }

  render() {
    if (this.state.error) {
      return (
        this.props.fallback ?? (
          <ErrorState title="Couldn't render this" message="Something went wrong displaying this content." />
        )
      );
    }
    return this.props.children;
  }
}
