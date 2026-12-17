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
        private static void Transfer()
        {
            var scope = Scope("Plants", 4);
            var plants = GetPlants().Enumerate()
                .Where(p => scope.Contains(p.getProperty("item_number")))
                .ToDictionary(p => p.getProperty("item_number"));
            if (plants.Count != scope.Count)
                throw new InvalidOperationException("One or more plants are missing in ARAS.");

            foreach (var number in scope)
            {
                string id = plants[number].getID();
                Item area = CheckIfFunctionalAreaAlreadyExists(number, id);
                if (!Found(area)) area = CreateFunctionalArea(number, id);
                GetSAPWorkplaceAndCreateInARAS(area, number, id);
            }
        }

        private static Item GetPlants()
        {
            Item mppLocation = inn.newItem("mpp_Location", "get");
            mppLocation.setAttribute("select", "id,item_number");

            Item result = mppLocation.apply();
            if (result.isError() || result.isEmpty())
            {
                throw new Exception($"No Plants Found.");
            }

            return result;
        }

        public static void GetSAPWorkplaceAndCreateInARAS(Item functionalArea, string plantNumber, string plantID)
        {
            string inputText = $"WERKS = '{plantNumber}'";
            IRfcFunction readTable;
            RfcRepository repo = destination.Repository;
            readTable = repo.CreateFunction("RFC_READ_TABLE");
            readTable.SetValue("QUERY_TABLE", "CRHD");
            readTable.SetValue("DELIMITER", "|");

            IRfcTable optTable = readTable.GetTable("OPTIONS");
            optTable.Append();
            optTable.SetValue("TEXT", inputText);

            IRfcTable fieldsTable = readTable.GetTable("FIELDS");
            fieldsTable.Append();
            fieldsTable.SetValue("FIELDNAME", "ARBPL");

            fieldsTable.Append();
            fieldsTable.SetValue("FIELDNAME", "VERWE");

            fieldsTable.Append();
            fieldsTable.SetValue("FIELDNAME", "VERAN");

            fieldsTable.Append();
            fieldsTable.SetValue("FIELDNAME", "OBJTY");

            fieldsTable.Append();
            fieldsTable.SetValue("FIELDNAME", "OBJID");

            fieldsTable.Append();
            fieldsTable.SetValue("FIELDNAME", "PLANV");

            fieldsTable.Append();
            fieldsTable.SetValue("FIELDNAME", "STEUS");

            fieldsTable.Append();
            fieldsTable.SetValue("FIELDNAME", "VGWTS");

            readTable.Invoke(destination);
            IRfcTable dtValues = readTable.GetTable("DATA");

            Console.WriteLine("================================================================================");
            Console.WriteLine($"Importing Workplaces for plant {plantNumber}");
            Console.WriteLine("================================================================================");
            foreach (var dataRow in dtValues)
            {
                string value = Convert.ToString(dataRow.GetValue("WA"));
                string[] valueList = value.Split('|').Select(v => v.Trim()).ToArray();
                if (valueList.Length != 8) throw new InvalidDataException("Invalid CRHD record.");
                string WorkCenter = valueList[0];

                string objectType = valueList[3];
                string objectID = valueList[4];
                string usage = valueList[5];
                string controlKey = valueList[6];
                string workCenterDescription = GetWorkCenterDescription(objectType, objectID);
                string standardValueKey = valueList[7];
                string costCenter = GetCostCenterID(GetWorkCenterCostCenter(objectType, objectID));
                Tuple<string, bool> WorkCenterDetails = CheckIfWorkCenterAlreadyExists(WorkCenter, plantID);
                if (WorkCenterDetails.Item2)
                {
                    Console.WriteLine($"Work Center {WorkCenter} already exists!");

                    if (!string.IsNullOrWhiteSpace(costCenter)) EditCostCenter(WorkCenterDetails.Item1, costCenter);
                    continue;
                }
                CreateWorkplaceInARAS(WorkCenter, workCenterDescription, usage, controlKey, standardValueKey, functionalArea.getID(), costCenter, plantID);
            }
        }

        public static string GetWorkCenterDescription(string objectType, string objectID)
        {
            string inputText = $"OBJTY = '{objectType}' AND OBJID = '{objectID}'";
            IRfcFunction readTable;
            RfcRepository repo = destination.Repository;
            readTable = repo.CreateFunction("RFC_READ_TABLE");
            readTable.SetValue("QUERY_TABLE", "CRTX");
            readTable.SetValue("DELIMITER", "|");

            IRfcTable optTable = readTable.GetTable("OPTIONS");
            optTable.Append();
            optTable.SetValue("TEXT", inputText);

            IRfcTable fieldsTable = readTable.GetTable("FIELDS");
            fieldsTable.Append();
            fieldsTable.SetValue("FIELDNAME", "KTEXT");

            readTable.Invoke(destination);
            IRfcTable dtValues = readTable.GetTable("DATA");
            foreach (var dataRow in dtValues)
            {
                return Convert.ToString(dataRow.GetValue("WA")).Trim();
            }
            return "";
        }

        public static void CreateWorkplaceInARAS(string workCenter, string workCenterDescription, string usage, string controlKey, string standardValueKey, string functionalAreaID, string costCenterID, string plantID)
        {

            Item gagWorkplace = inn.newItem("GAG_Workplace", "add");
            gagWorkplace.setProperty("item_number", workCenter);
            gagWorkplace.setProperty("gag_plant", plantID);
            gagWorkplace.setProperty("name", workCenterDescription);
            gagWorkplace.setProperty("gag_usage", usage);
            gagWorkplace.setProperty("gag_control_key", controlKey);
            gagWorkplace.setProperty("gag_standards_value_key", standardValueKey);
            gagWorkplace.setProperty("gag_production_area", functionalAreaID);
            gagWorkplace.setProperty("description", "Migrated from SAP");
            if (!string.IsNullOrEmpty(costCenterID))
            { gagWorkplace.setProperty("gag_cost_center", costCenterID); }

            Item identity = gagWorkplace.createPropertyItem("gag_responsible_person", "Identity", "get");
            identity.setProperty("name", "Innovator Admin");

            Item result = gagWorkplace.apply();

            Contract.ThrowIfError(result);
            Console.WriteLine($"Work Center {workCenter} created!");
        }

        public static Tuple<string, bool> CheckIfWorkCenterAlreadyExists(string itemNumber, string plantID)
        {
            Item gAGWorkplace = inn.newItem("GAG_Workplace", "get");
            gAGWorkplace.setProperty("item_number", itemNumber);
            gAGWorkplace.setProperty("gag_plant", plantID);
            Item result = gAGWorkplace.apply();
            if (Found(result))
            {
                return Tuple.Create(result.getID(), true);
            }
            return Tuple.Create(string.Empty, false);
        }

        public static Item CreateFunctionalArea(string plantNumber, string plantID)
        {
            Item gAGProductionArea = inn.newItem("GAG_ProductionArea", "add");
            gAGProductionArea.setProperty("gag_plant", plantID);
            gAGProductionArea.setProperty("gag_name", $"Functional Area for Plant {plantNumber}");

            Item result = gAGProductionArea.apply();
            Contract.ThrowIfError(result);
            return result;
        }

        public static Item CheckIfFunctionalAreaAlreadyExists(string plantNumber, string plantID)
        {
            Item gAGProductionArea = inn.newItem("GAG_ProductionArea", "get");

            gAGProductionArea.setProperty("gag_plant", plantID);
            gAGProductionArea.setProperty("gag_name", $"Functional Area for Plant {plantNumber}");
            Item result = gAGProductionArea.apply();

            return result;
        }

        public static string GetWorkCenterCostCenter(string objectType, string objectID)
        {
            string inputText = $"OBJTY = '{objectType}' AND OBJID = '{objectID}'";
            IRfcFunction readTable;
            RfcRepository repo = destination.Repository;
            readTable = repo.CreateFunction("RFC_READ_TABLE");
            readTable.SetValue("QUERY_TABLE", "CRCO");
            readTable.SetValue("DELIMITER", "|");

            IRfcTable optTable = readTable.GetTable("OPTIONS");
            optTable.Append();
            optTable.SetValue("TEXT", inputText);

            IRfcTable fieldsTable = readTable.GetTable("FIELDS");
            fieldsTable.Append();
            fieldsTable.SetValue("FIELDNAME", "KOSTL");

            readTable.Invoke(destination);
            IRfcTable dtValues = readTable.GetTable("DATA");
            foreach (var dataRow in dtValues)
            {
                return Convert.ToString(dataRow.GetValue("WA")).Trim();
            }
            return "";
        }

        public static string GetCostCenterID(string costCenterName)
        {
            if (string.IsNullOrEmpty(costCenterName)) { return string.Empty; }
            Item costCenter = inn.newItem("GAG_CostCenter", "get");

            costCenter.setProperty("keyed_name", costCenterName);

            Item result = costCenter.apply();
            if (Found(result))
            {
                return result.getID();
            }
            else
            {
                Item costCenterAdd = inn.newItem("GAG_CostCenter", "add");
                costCenterAdd.setProperty("gag_cost_center", costCenterName);

                Item result1 = costCenterAdd.apply();
                Contract.ThrowIfError(result1);
                return result1.getID();
            }

        }

        public static void EditCostCenter(string workCenterID, string costCenterID)
        {
            Item gAGWorkplace = inn.newItem("GAG_Workplace", "edit");
            gAGWorkplace.setID(workCenterID);
            gAGWorkplace.setProperty("gag_cost_center", costCenterID);

            Item result = gAGWorkplace.apply();
            Contract.ThrowIfError(result);
        }
    }
}
