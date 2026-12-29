# Google Sheets

Enable the Google Sheets API in your Google Cloud project and create an OAuth client. Authorize the Google account that can access your spreadsheet with the `https://www.googleapis.com/auth/spreadsheets` scope and offline access, then save the client ID, client secret, and refresh token in the PinPilot data source. PinPilot exchanges the refresh token for short-lived access tokens when it runs an action. OAuth apps in Google's Testing status can receive refresh tokens that expire after seven days.

Enter the spreadsheet ID from the URL between `/d/` and the next slash. To set up OAuth using Google's OAuth 2.0 Playground, register `https://developers.google.com/oauthplayground` as an authorized redirect URI for a Web application client, choose **Use your own OAuth credentials**, request the scope above, and exchange the authorization code for tokens.

- **Read rows** accepts A1 notation such as `Readings!A1:C100` and returns the resolved range, row count, and values.
- **Append row** accepts a target range and an array of cells. Supply text, numbers, or booleans. Use an empty string for a blank cell. Literal input is the default. Choose **Interpret like the Sheets editor** when you want Sheets to parse values such as formulas.

For automated logging, bind workflow values to cells in **Append row** and point it at the tab or table range. Each successful invocation appends a row.

[Google OAuth setup and token refresh](https://developers.google.com/identity/protocols/oauth2/web-server) · [Google Sheets values API](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets.values)
