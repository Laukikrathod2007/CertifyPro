/**
 * CertifyPro Google Forms -> certificate issue and email trigger.
 * Configure CERTIFYPRO_API_BASE and CERTIFYPRO_API_KEY in Script Properties.
 * Edit FIELD_* constants to match the exact Google Form question titles.
 */
const FIELD_NAME = 'Full name';
const FIELD_EMAIL = 'Email address';
const FIELD_DISPLAY_NAME = 'Certificate name'; // Optional question.
const FIELD_EVENT_NAME = 'Course or event'; // Optional question.

function onFormSubmit(event) {
  if (!event || !event.namedValues || !event.range) {
    throw new Error('Install this function as a spreadsheet form-submit trigger.');
  }

  const properties = PropertiesService.getScriptProperties();
  const baseUrl = (properties.getProperty('CERTIFYPRO_API_BASE') || '').replace(/\/$/, '');
  const apiKey = properties.getProperty('CERTIFYPRO_API_KEY');
  if (!baseUrl || !apiKey) {
    throw new Error('Set CERTIFYPRO_API_BASE and CERTIFYPRO_API_KEY in Script Properties.');
  }

  const name = firstAnswer_(event.namedValues, FIELD_NAME);
  const email = firstAnswer_(event.namedValues, FIELD_EMAIL);
  if (!name || !email) {
    throw new Error('The configured name and email questions must both have answers.');
  }

  // A response row is stable across trigger retries. Reuse this key on every retry.
  const sheet = event.range.getSheet();
  const eventId = 'google-form:' + sheet.getSheetId() + ':' + event.range.getRow();
  const payload = { name: name, email: email };
  const displayName = firstAnswer_(event.namedValues, FIELD_DISPLAY_NAME);
  const eventName = firstAnswer_(event.namedValues, FIELD_EVENT_NAME);
  if (displayName) payload.display_name = displayName;
  if (eventName) payload.event_name = eventName;

  let lastError = '';
  for (let attempt = 0; attempt < 5; attempt += 1) {
    const response = UrlFetchApp.fetch(baseUrl + '/api/v1/credentials', {
      method: 'post',
      contentType: 'application/json',
      headers: { 'X-API-Key': apiKey, 'Idempotency-Key': eventId },
      payload: JSON.stringify(payload),
      muteHttpExceptions: true,
    });
    const code = response.getResponseCode();
    if (code >= 200 && code < 300) return JSON.parse(response.getContentText());

    lastError = 'CertifyPro returned HTTP ' + code + ': ' + response.getContentText();
    if (code !== 409 && code < 500) break;
    Utilities.sleep(Math.min(1000 * Math.pow(2, attempt), 8000));
  }
  throw new Error(lastError || 'CertifyPro request failed.');
}

function firstAnswer_(answers, title) {
  const values = answers[title];
  return values && values.length ? String(values[0]).trim() : '';
}
