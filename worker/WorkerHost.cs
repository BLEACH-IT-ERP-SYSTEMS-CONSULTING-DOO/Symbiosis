using Aras.Ark.Common;
using Aras.IOM;
using SAP.Middleware.Connector;
using System;
using System.Collections.Generic;
using System.Configuration;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace Symbiosis.Workers
{
    internal static partial class Program
    {
        private static Innovator inn;
        private static RfcDestination destination;

        private static string Required(string key)
        {
            string value = ConfigurationManager.AppSettings[key];
            if (string.IsNullOrWhiteSpace(value))
                throw new ConfigurationErrorsException("Missing setting: " + key);
            return value;
        }

        // Only explicit scope. Missing or malformed codes must not broaden an RFC query.
        private static List<string> Scope(string key, int width)
        {
            var values = Required(key).Split(',').Select(v => v.Trim()).Distinct().ToList();
            if (values.Any(v => v.Length > width || !Regex.IsMatch(v, "^[A-Za-z0-9_-]+$")))
                throw new ConfigurationErrorsException("Invalid code in " + key);
            return values;
        }

        private static bool Found(Item result)
        {
            if (result.isEmpty()) return false;
            Contract.ThrowIfError(result);
            if (result.getItemCount() != 1)
                throw new InvalidDataException("Ambiguous ARAS lookup.");
            return true;
        }

        private static int Main()
        {
            string phase = "configuration";
            try
            {
                var url = new Uri(Required("url"), UriKind.Absolute);
                if (url.Scheme != Uri.UriSchemeHttps || url.UserInfo.Length != 0)
                    throw new ConfigurationErrorsException("Use an HTTPS ARAS URL without credentials.");
                var connection = IomFactory.CreateHttpServerConnection(url.AbsoluteUri,
                    Required("database"), Required("user"),
                    Environment.GetEnvironmentVariable("SYMBIOSIS_ARAS_PASSWORD") ?? Required("password"));
                phase = "ARAS login";
                Contract.ThrowIfError(connection.Login());
                try
                {
                    inn = IomFactory.CreateInnovator(connection);
                    phase = "SAP connection";
                    destination = RfcDestinationManager.GetDestination(GetParameters(GetSAPInterfaceSettings()));
                    RfcSessionManager.BeginContext(destination);
                    try
                    {
                        destination.Ping();
                        phase = "transfer";
                        Transfer();
                    }
                    finally
                    {
                        RfcSessionManager.EndContext(destination);
                    }
                }
                finally
                {
                    connection.Logout();
                }
                Console.WriteLine("PROCESS COMPLETED");
                return 0;
            }
            catch (ConfigurationErrorsException ex)
            {
                Console.Error.WriteLine("Configuration error: " + ex.BareMessage);
                return 2;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"PROCESS FAILED ({phase}, {ex.GetType().Name})");
                return 1;
            }
        }

        private static Item GetSAPInterfaceSettings()
        {
            Item queryPart = inn.newItem("GAG_SAPInterfaceSettings", "get");
            queryPart.setProperty("gag_active", "1");
            Item queryResult = queryPart.apply();
            Contract.ThrowIfError(queryResult, "No SAP Connection Found. Contact Admin");
            return queryResult;
        }

        private static RfcConfigParameters GetParameters(Item sapConnectionResult)
        {
            Item cryptoConfiguration = GetConfig();
            string password = sapConnectionResult.getProperty("gag_sap_user_password");
            password = DecryptPassword(
                password,
                cryptoConfiguration.getProperty("key"),
                cryptoConfiguration.getProperty("IV"),
                cryptoConfiguration.getProperty("separator"));
            RfcConfigParameters parameters = new RfcConfigParameters()
            {
                [RfcConfigParameters.Name] = sapConnectionResult.getProperty("gag_name"),
                [RfcConfigParameters.User] = sapConnectionResult.getProperty("gag_sap_user_login"),
                [RfcConfigParameters.Password] = password,
                [RfcConfigParameters.PeakConnectionsLimit] = sapConnectionResult.getProperty("gag_peak_connection_limit"),
                [RfcConfigParameters.ConnectionIdleTimeout] = sapConnectionResult.getProperty("gag_connection_idle_time_out"),
                [RfcConfigParameters.Language] = sapConnectionResult.getProperty("gag_language"),
                [RfcConfigParameters.AppServerHost] = sapConnectionResult.getProperty("gag_app_server_host"),
                [RfcConfigParameters.SystemNumber] = sapConnectionResult.getProperty("gag_system_number"),
                [RfcConfigParameters.Client] = sapConnectionResult.getProperty("gag_client"),
                [RfcConfigParameters.UseSAPGui] = "0"
            };
            return parameters;
        }

        private static Item GetConfig()
        {
            Item method = inn.applyMethod("GAG_GetLDAPCryptographyConfig", "");
            Contract.ThrowIfError(method);
            return method;
        }

        private static string DecryptPassword(string password, string key, string iv, string separator)
        {
            byte[] passwordBytes = password
                .Split(new[] { separator }, StringSplitOptions.None)
                .Select(byte.Parse)
                .ToArray();

            using (System.Security.Cryptography.Aes aesAlg = System.Security.Cryptography.Aes.Create())
            {
                aesAlg.Key = Encoding.Default.GetBytes(key);
                aesAlg.IV = Encoding.Default.GetBytes(iv);
                System.Security.Cryptography.ICryptoTransform decryptor =
                    aesAlg.CreateDecryptor(aesAlg.Key, aesAlg.IV);
                using (var msDecrypt = new MemoryStream(passwordBytes))
                using (var csDecrypt = new System.Security.Cryptography.CryptoStream(msDecrypt, decryptor,
                        System.Security.Cryptography.CryptoStreamMode.Read))
                using (var srDecrypt = new StreamReader(csDecrypt))
                {
                    return srDecrypt.ReadToEnd();
                }
            }
        }
    }
}
