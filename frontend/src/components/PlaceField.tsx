import { useState, type KeyboardEvent } from 'react'
import { usePlaceSuggestions } from '../hooks/usePlaceSuggestions'

interface Props {
  name: 'origin' | 'destination'
  label: string
  value: string
  onChange: (value: string) => void
  /** The id of the error message, if there is one. */
  errorId?: string
}

/** A text box that suggests places. Any other text can still be typed. */
export function PlaceField({ name, label, value, onChange, errorId }: Props) {
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1) // -1 is the text box itself
  const places = usePlaceSuggestions(value, open)
  const current = places[active]
  const listId = `${name}-suggestions`

  const close = () => {
    setOpen(false)
    setActive(-1)
  }
  const choose = (place: string) => {
    onChange(place)
    close()
  }

  const handleKey = (event: KeyboardEvent) => {
    if (event.nativeEvent.isComposing) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setOpen(true)
      const stops = places.length + 1
      const step = event.key === 'ArrowDown' ? 1 : -1
      setActive(((active + 1 + step + stops) % stops) - 1)
    } else if (event.key === 'Escape') {
      close()
    } else if (event.key === 'Enter') {
      // Enter picks the highlighted place. Without one, it submits the form as usual.
      if (current) {
        event.preventDefault()
        choose(current)
      } else close()
    }
  }

  return (
    <div className="place-field">
      <span className={`${name}-mark`} aria-hidden="true" />
      <div className="field-body">
        <label htmlFor={name}>{label}</label>
        <input
          type="text"
          id={name}
          name={name}
          value={value}
          placeholder="City, state or address"
          autoComplete="off"
          spellCheck={false}
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={places.length > 0}
          aria-controls={places.length > 0 ? listId : undefined}
          aria-activedescendant={current ? `${listId}-${active}` : undefined}
          aria-invalid={errorId !== undefined}
          aria-describedby={errorId}
          onChange={(event) => {
            onChange(event.target.value)
            setOpen(true)
            setActive(-1)
          }}
          onKeyDown={handleKey}
          onBlur={close}
        />
      </div>
      {places.length > 0 && (
        <ul
          id={listId}
          className="suggestions"
          role="listbox"
          aria-label={`${label} suggestions`}
          onMouseDown={(event) => event.preventDefault()} // keeps the focus in the text box
        >
          {places.map((place, index) => (
            <li
              key={place}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === active}
              onClick={() => choose(place)}
            >
              {place}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
