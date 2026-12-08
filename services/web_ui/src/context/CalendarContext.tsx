import React, { createContext, useContext, useEffect, useState } from 'react';

export type CalendarType = 'jalali' | 'gregorian';
export type NumberSystem = 'persian' | 'latin';

interface CalendarContextType {
  calendarType: CalendarType;
  setCalendarType: (type: CalendarType) => void;
  toggleCalendarType: () => void;
  numberSystem: NumberSystem;
  setNumberSystem: (numSys: NumberSystem) => void;
  formatDate: (
    dateInput: string | number | Date | null | undefined,
    options?: Intl.DateTimeFormatOptions
  ) => string;
  formatDateTime: (
    dateInput: string | number | Date | null | undefined,
    options?: Intl.DateTimeFormatOptions
  ) => string;
  formatTime: (
    dateInput: string | number | Date | null | undefined,
    options?: Intl.DateTimeFormatOptions
  ) => string;
  getRelativeTime: (
    dateInput: string | number | Date | null | undefined
  ) => string;
}

const CalendarContext = createContext<CalendarContextType | undefined>(undefined);

const CALENDAR_STORAGE_KEY = 'sovereign_calendar';
const NUM_SYSTEM_STORAGE_KEY = 'sovereign_calendar_numbers';

function parseDate(dateInput: string | number | Date | null | undefined): Date | null {
  if (!dateInput) return null;
  if (dateInput instanceof Date) {
    return isNaN(dateInput.getTime()) ? null : dateInput;
  }
  if (typeof dateInput === 'number') {
    const d = new Date(dateInput);
    return isNaN(d.getTime()) ? null : d;
  }
  try {
    let s = String(dateInput).trim();
    if (!s) return null;
    if (!s.endsWith('Z') && !s.includes('+') && !s.includes('T')) {
      // e.g. "2026-09-08 10:32"
      s = s.replace(' ', 'T');
    }
    if (!s.endsWith('Z') && !s.includes('+')) {
      s += 'Z';
    }
    const d = new Date(s);
    if (!isNaN(d.getTime())) return d;
    // fallback direct parse
    const fallback = new Date(dateInput);
    return isNaN(fallback.getTime()) ? null : fallback;
  } catch {
    return null;
  }
}

export const CalendarProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [calendarType, setCalendarTypeState] = useState<CalendarType>(() => {
    try {
      const stored = localStorage.getItem(CALENDAR_STORAGE_KEY);
      if (stored === 'jalali' || stored === 'gregorian') {
        return stored;
      }
    } catch {
      // ignore
    }
    // Default to solar hijri (jalali) for sovereign Persian user base
    return 'jalali';
  });

  const [numberSystem, setNumberSystemState] = useState<NumberSystem>(() => {
    try {
      const stored = localStorage.getItem(NUM_SYSTEM_STORAGE_KEY);
      if (stored === 'persian' || stored === 'latin') {
        return stored;
      }
    } catch {
      // ignore
    }
    return 'persian';
  });

  useEffect(() => {
    try {
      localStorage.setItem(CALENDAR_STORAGE_KEY, calendarType);
    } catch {
      // ignore
    }
  }, [calendarType]);

  useEffect(() => {
    try {
      localStorage.setItem(NUM_SYSTEM_STORAGE_KEY, numberSystem);
    } catch {
      // ignore
    }
  }, [numberSystem]);

  const setCalendarType = (type: CalendarType) => {
    setCalendarTypeState(type);
  };

  const toggleCalendarType = () => {
    setCalendarTypeState((prev) => (prev === 'jalali' ? 'gregorian' : 'jalali'));
  };

  const setNumberSystem = (numSys: NumberSystem) => {
    setNumberSystemState(numSys);
  };

  const formatDate = (
    dateInput: string | number | Date | null | undefined,
    options?: Intl.DateTimeFormatOptions
  ): string => {
    const d = parseDate(dateInput);
    if (!d) return '—';

    try {
      if (calendarType === 'jalali') {
        const locale = numberSystem === 'latin' ? 'fa-IR-u-ca-persian-nu-latn' : 'fa-IR-u-ca-persian';
        const defaultOptions: Intl.DateTimeFormatOptions = {
          calendar: 'persian',
          year: 'numeric',
          month: 'short',
          day: 'numeric',
          ...options,
        };
        return new Intl.DateTimeFormat(locale, defaultOptions).format(d);
      } else {
        const defaultOptions: Intl.DateTimeFormatOptions = {
          year: 'numeric',
          month: 'short',
          day: 'numeric',
          ...options,
        };
        return new Intl.DateTimeFormat('en-US', defaultOptions).format(d);
      }
    } catch {
      return d.toLocaleDateString();
    }
  };

  const formatDateTime = (
    dateInput: string | number | Date | null | undefined,
    options?: Intl.DateTimeFormatOptions
  ): string => {
    const d = parseDate(dateInput);
    if (!d) return '—';

    try {
      if (calendarType === 'jalali') {
        const locale = numberSystem === 'latin' ? 'fa-IR-u-ca-persian-nu-latn' : 'fa-IR-u-ca-persian';
        const defaultOptions: Intl.DateTimeFormatOptions = {
          calendar: 'persian',
          year: 'numeric',
          month: 'short',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
          ...options,
        };
        return new Intl.DateTimeFormat(locale, defaultOptions).format(d);
      } else {
        const defaultOptions: Intl.DateTimeFormatOptions = {
          year: 'numeric',
          month: 'short',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
          ...options,
        };
        return new Intl.DateTimeFormat('en-US', defaultOptions).format(d);
      }
    } catch {
      return d.toLocaleString();
    }
  };

  const formatTime = (
    dateInput: string | number | Date | null | undefined,
    options?: Intl.DateTimeFormatOptions
  ): string => {
    const d = parseDate(dateInput);
    if (!d) return '—';

    try {
      if (calendarType === 'jalali') {
        const locale = numberSystem === 'latin' ? 'fa-IR-u-ca-persian-nu-latn' : 'fa-IR-u-ca-persian';
        const defaultOptions: Intl.DateTimeFormatOptions = {
          calendar: 'persian',
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          ...options,
        };
        return new Intl.DateTimeFormat(locale, defaultOptions).format(d);
      } else {
        const defaultOptions: Intl.DateTimeFormatOptions = {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          ...options,
        };
        return new Intl.DateTimeFormat('en-US', defaultOptions).format(d);
      }
    } catch {
      return d.toLocaleTimeString();
    }
  };

  const getRelativeTime = (
    dateInput: string | number | Date | null | undefined
  ): string => {
    const d = parseDate(dateInput);
    if (!d) return 'just now';

    const now = new Date();
    const diffMs = now.getTime() - d.getTime();
    if (diffMs < 0) return 'just now';

    const diffSec = Math.floor(diffMs / 1000);
    if (diffSec < 60) return 'just now';

    const diffMin = Math.floor(diffSec / 60);
    if (diffMin < 60) return `${diffMin}m ago`;

    const diffHours = Math.floor(diffMin / 60);
    if (diffHours < 24) return `about ${diffHours} hour${diffHours > 1 ? 's' : ''} ago`;

    const diffDays = Math.floor(diffHours / 24);
    if (diffDays === 1) return 'yesterday';
    if (diffDays < 30) return `${diffDays} days ago`;

    const diffMonths = Math.floor(diffDays / 30);
    if (diffMonths < 12) return `${diffMonths} month${diffMonths > 1 ? 's' : ''} ago`;

    return formatDate(d);
  };

  return (
    <CalendarContext.Provider
      value={{
        calendarType,
        setCalendarType,
        toggleCalendarType,
        numberSystem,
        setNumberSystem,
        formatDate,
        formatDateTime,
        formatTime,
        getRelativeTime,
      }}
    >
      {children}
    </CalendarContext.Provider>
  );
};

export const useCalendar = (): CalendarContextType => {
  const context = useContext(CalendarContext);
  if (!context) {
    throw new Error('useCalendar must be used within a CalendarProvider');
  }
  return context;
};
