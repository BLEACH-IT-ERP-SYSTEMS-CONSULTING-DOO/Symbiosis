using Aras.Ark.Common;
using Aras.IOM;
using SAP.Middleware.Connector;
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace Symbiosis.Workers
{
    internal static partial class Program
    {
        private static int counter = 1;
        private const string Language = "E";

        private static void Transfer()
        {
            var plants = Scope("Plants", 4);
            var warehouses = Scope("Warehouses", 3);
            MigrateStorageLocations(plants);
            MigrateStorageAreas(warehouses);
            MigrateStorageBins(warehouses);
        }

        public static void MigrateStorageLocations(List<string> plants)
        {
            foreach (string werks in plants)
            {
                Console.WriteLine("================================================================================");
                Console.WriteLine($"Importing Storage Locations for plant {werks}   (SAP table T001L)");
                Console.WriteLine("================================================================================");

                List<string[]> rows = ReadTable("T001L", $"WERKS = '{werks}'", "WERKS", "LGORT", "LGOBE");
                foreach (string[] r in rows)
                {
                    CreateOrUpdateStorageLocation(r[0], r[1], r.Length > 2 ? r[2] : string.Empty);
                }
            }
        }

        public static void CreateOrUpdateStorageLocation(string werks, string lgort, string description)
        {
            string plantId = GetPlantId(werks);
            if (string.IsNullOrEmpty(plantId))
            {
                throw new InvalidOperationException("Missing parent plant in ARAS.");
            }

            Tuple<string, bool> existing = CheckIfStorageLocationExists(lgort, plantId);
            if (existing.Item2)
            {
                Console.WriteLine($"{counter++}. Storage Location {werks}/{lgort} already exists.");
                return;
            }

            Item loc = inn.newItem("GAG_StorageLocation", "add");
            // If GAG_StorageLocation requires a GLOBALLY unique item_number, use $"{werks}-{lgort}".
            loc.setProperty("item_number", lgort);                 // SAP LGORT
            loc.setProperty("name", string.IsNullOrEmpty(description) ? lgort : description); // SAP LGOBE
            loc.setProperty("gag_storage_location", lgort);        // SAP LGORT (raw code)
            loc.setProperty("gag_plant", plantId);                 // -> mpp_Location (relationship/item property)
            loc.setProperty("gag_migrated_from", "SAP");

            Item result = loc.apply();
            Contract.ThrowIfError(result);
            Console.WriteLine($"{counter++}. Storage Location {werks}/{lgort} created.");
        }

        public static Tuple<string, bool> CheckIfStorageLocationExists(string lgort, string plantId)
        {
            Item loc = inn.newItem("GAG_StorageLocation", "get");
            loc.setProperty("item_number", lgort);
            loc.setProperty("gag_plant", plantId);
            Item result = loc.apply();
            return Found(result) ? Tuple.Create(result.getID(), true) : Tuple.Create(string.Empty, false);
        }

        //  2) STORAGE AREAS (= Storage Types)  ---  SAP table T301T  ---  ARAS GAG_StorageArea

        public static void MigrateStorageAreas(List<string> warehouses)
        {
            foreach (string lgnum in warehouses)
            {
                Console.WriteLine("================================================================================");
                Console.WriteLine($"Importing Storage Areas (Storage Types) for warehouse {lgnum}   (SAP table T301T)");
                Console.WriteLine("================================================================================");

                List<string[]> rows = ReadTable("T301T", $"SPRAS = '{Language}' AND LGNUM = '{lgnum}'",
                    "LGNUM", "LGTYP", "LTYPT");
                foreach (string[] r in rows)
                {
                    CreateOrUpdateStorageArea(r[0], r[1], r.Length > 2 ? r[2] : string.Empty);
                }
            }
        }

        public static void CreateOrUpdateStorageArea(string lgnum, string lgtyp, string description)
        {
            Tuple<string, bool> existing = CheckIfStorageAreaExists(lgtyp, lgnum);
            if (existing.Item2)
            {
                Console.WriteLine($"{counter++}. Storage Area {lgnum}/{lgtyp} already exists.");
                return;
            }

            Item area = inn.newItem("GAG_StorageArea", "add");
            area.setProperty("item_number", lgtyp);                // SAP LGTYP
            area.setProperty("name", string.IsNullOrEmpty(description) ? lgtyp : description); // SAP LTYPT
            area.setProperty("gag_storage_type", lgtyp);           // SAP LGTYP (raw code)
            area.setProperty("gag_warehouse_number", lgnum);       // SAP LGNUM
            area.setProperty("gag_migrated_from", "SAP");

            Item result = area.apply();
            Contract.ThrowIfError(result);
            Console.WriteLine($"{counter++}. Storage Area {lgnum}/{lgtyp} created.");
        }

        public static Tuple<string, bool> CheckIfStorageAreaExists(string lgtyp, string lgnum)
        {
            Item area = inn.newItem("GAG_StorageArea", "get");
            area.setProperty("item_number", lgtyp);
            area.setProperty("gag_warehouse_number", lgnum);
            Item result = area.apply();
            return Found(result) ? Tuple.Create(result.getID(), true) : Tuple.Create(string.Empty, false);
        }

        public static string GetStorageAreaId(string lgnum, string lgtyp)
        {
            Item area = inn.newItem("GAG_StorageArea", "get");
            area.setAttribute("select", "id");
            area.setProperty("item_number", lgtyp);
            area.setProperty("gag_warehouse_number", lgnum);
            Item result = area.apply();
            return Found(result) ? result.getID() : string.Empty;
        }

        //  3) STORAGE BINS  ---  SAP table LAGP  ---  ARAS GAG_StorageBin

        public static void MigrateStorageBins(List<string> warehouses)
        {
            foreach (string lgnum in warehouses)
            {
                Console.WriteLine("================================================================================");
                Console.WriteLine($"Importing Storage Bins for warehouse {lgnum}   (SAP table LAGP)");
                Console.WriteLine("================================================================================");

                List<string[]> rows = ReadTable("LAGP", $"LGNUM = '{lgnum}'",
                    "LGNUM", "LGTYP", "LGPLA", "LGBER", "LPTYP");
                foreach (string[] r in rows)
                {
                    CreateOrUpdateStorageBin(
                        r[0],
                        r[1],
                        r.Length > 2 ? r[2] : string.Empty,
                        r.Length > 3 ? r[3] : string.Empty,
                        r.Length > 4 ? r[4] : string.Empty);
                }
            }
        }

        public static void CreateOrUpdateStorageBin(string lgnum, string lgtyp, string lgpla, string lgber, string lptyp)
        {
            // Resolve the parent Storage Area (Storage Type) so we can wire the hierarchy.
            string areaId = GetStorageAreaId(lgnum, lgtyp);
            if (string.IsNullOrEmpty(areaId))
            {
                throw new InvalidOperationException("Missing parent storage area in ARAS.");
            }

            Tuple<string, bool> existing = CheckIfStorageBinExists(lgpla, lgnum, areaId);
            if (existing.Item2)
            {
                Console.WriteLine($"{counter++}. Storage Bin {lgnum}/{lgtyp}/{lgpla} already exists.");
                return;
            }

            Item bin = inn.newItem("GAG_StorageBin", "add");
            bin.setProperty("item_number", lgpla);                 // SAP LGPLA
            bin.setProperty("name", lgpla);                        // bins have no SAP description; reuse the code
            bin.setProperty("gag_storage_bin", lgpla);             // SAP LGPLA (raw code)
            bin.setProperty("gag_warehouse_number", lgnum);        // SAP LGNUM
            bin.setProperty("gag_storage_section", lgber);         // SAP LGBER
            bin.setProperty("gag_storage_bin_type", lptyp);        // SAP LPTYP
            bin.setProperty("gag_migrated_from", "SAP");
            if (!string.IsNullOrEmpty(areaId))
            {
                bin.setProperty("gag_storage_area", areaId);       // -> GAG_StorageArea
            }

            Item result = bin.apply();
            Contract.ThrowIfError(result);
            Console.WriteLine($"{counter++}. Storage Bin {lgnum}/{lgtyp}/{lgpla} created.");
        }

        public static Tuple<string, bool> CheckIfStorageBinExists(string lgpla, string lgnum, string areaId)
        {
            Item bin = inn.newItem("GAG_StorageBin", "get");
            bin.setProperty("item_number", lgpla);
            // A bin is unique by warehouse + storage type + bin. The areaId already encodes
            // warehouse + storage type, so it is the most precise dedup key when available.
            if (!string.IsNullOrEmpty(areaId))
            {
                bin.setProperty("gag_storage_area", areaId);
            }
            else
            {
                bin.setProperty("gag_warehouse_number", lgnum);
            }
            Item result = bin.apply();
            return Found(result) ? Tuple.Create(result.getID(), true) : Tuple.Create(string.Empty, false);
        }

        //  SHARED HELPERS

        // Resolve an ARAS plant (mpp_Location) id from a SAP plant code (WERKS).
        public static string GetPlantId(string werks)
        {
            Item plant = inn.newItem("mpp_Location", "get");
            plant.setAttribute("select", "id");
            plant.setProperty("item_number", werks);
            Item result = plant.apply();
            return Found(result) ? result.getID() : string.Empty;
        }

        // Generic RFC_READ_TABLE wrapper. Returns one string[] per row, already split on the
        // delimiter and trimmed (RFC_READ_TABLE pads every field to its full column width).
        //
        //   queryTable  - SAP table name (e.g. "T001L")
        //   whereClause - SQL-like WHERE for the OPTIONS table (max 72 chars per line in SAP)
        //   fields      - column names in the order you want them back
        public static List<string[]> ReadTable(string queryTable, string whereClause, params string[] fields)
        {
            RfcRepository repo = destination.Repository;
            IRfcFunction readTable = repo.CreateFunction("RFC_READ_TABLE");
            readTable.SetValue("QUERY_TABLE", queryTable);
            readTable.SetValue("DELIMITER", "|");

            if (!string.IsNullOrWhiteSpace(whereClause))
            {
                IRfcTable optTable = readTable.GetTable("OPTIONS");
                optTable.Append();
                optTable.SetValue("TEXT", whereClause);
            }

            IRfcTable fieldsTable = readTable.GetTable("FIELDS");
            foreach (string field in fields)
            {
                fieldsTable.Append();
                fieldsTable.SetValue("FIELDNAME", field);
            }

            readTable.Invoke(destination);

            IRfcTable data = readTable.GetTable("DATA");
            List<string[]> rows = new List<string[]>();
            foreach (IRfcStructure row in data)
            {
                string wa = Convert.ToString(row.GetValue("WA"));
                string[] cols = wa.Split('|');
                if (cols.Length != fields.Length)
                    throw new InvalidDataException("Unexpected field count in " + queryTable);
                for (int i = 0; i < cols.Length; i++)
                {
                    cols[i] = cols[i].Trim();
                }
                rows.Add(cols);
            }
            return rows;
        }

    }
}
