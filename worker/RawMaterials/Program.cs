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
        private static readonly Dictionary<string, string> arasSAPproperties = new Dictionary<string, string>();
        private static readonly List<Tuple<string, string, string>> arasSAPPropertyValues = new List<Tuple<string, string, string>>();

        private static void Transfer()
        {
            string className = Required("ClassName");
            string classNumber = Required("ClassNumber");
            var numbers = Scope("MaterialNumbers", 18);
            GetClassCharacteristics(className);
            foreach (string number in numbers)
            {
                if (CheckIfMaterialAlreadyExists(number))
                {
                    Console.WriteLine($"{number} already exists!");
                    continue;
                }
                GetMaterialDetailsAndCreateMaterialInARAS(number, classNumber, className);
            }
        }

        public static void GetClassCharacteristics(string className)
        {
            Item xClass = inn.newItem("xClass", "get");
            xClass.setAttribute("select", "id");
            xClass.setProperty("keyed_name", className);

            Item xClassXPropertyDefinition = xClass.createRelationship("xClass_xPropertyDefinition", "get");
            xClassXPropertyDefinition.setAttribute("select", "related_id");

            Item xPropertyDefinition = xClassXPropertyDefinition.createRelatedItem("xPropertyDefinition", "get");
            xPropertyDefinition.setAttribute("select", "name,gag_external_characteristic");
            xPropertyDefinition.setPropertyCondition("gag_external_characteristic", "is not null");

            Item result = xClass.apply();
            Contract.ThrowIfError(result);

            Item xProperties = result.getRelationships("xClass_xPropertyDefinition");
            foreach (Item xProperty in xProperties.Enumerate())
            {
                Item propertyDefinition = xProperty.getRelatedItem();
                string arasPropertyName = propertyDefinition.getProperty("name");
                string SAPPropertyName = propertyDefinition.getProperty("gag_external_characteristic");
                arasSAPproperties.Add(arasPropertyName, SAPPropertyName);
            }
        }

        public static void CreateMaterialInARAS(string itemNumber, string name, string className, string sapUOM)
        {
            itemNumber = itemNumber.TrimStart(new Char[] { '0' });
            Item part = inn.newItem("Part", "add");
            part.setProperty("item_number", itemNumber);
            part.setProperty("classification", "Raw Material");
            part.setProperty("major_rev", "-");

            part.setProperty("gag_migrated_from", "SAP");
            part.setProperty("name", name);
            part.setProperty("gag_sap_unit_of_measure", GetSAPUnitOfMeasure(sapUOM));

            Item partXClass = part.createRelationship("Part_xClass", "add");

            Item xClass = partXClass.createRelatedItem("xClass", "get");
            xClass.setAttribute("select", "id");
            xClass.setProperty("keyed_name", className);

            foreach (Tuple<string, string, string> arasSAPPropertyValue in arasSAPPropertyValues)
            {
                part.setProperty(arasSAPPropertyValue.Item1, arasSAPPropertyValue.Item3);
                part.setPropertyAttribute(arasSAPPropertyValue.Item1, "set", "value");
            }

            Item result = part.apply();
            Contract.ThrowIfError(result);
            result.setAction("promoteItem");
            result.setProperty("state", "50");
            Contract.ThrowIfError(result.apply());
            Console.WriteLine($"{itemNumber} created!");
        }

        public static void GetMaterialDetailsAndCreateMaterialInARAS(string sapMaterialNumber, string classNumber, string className)
        {
            GetCharacteristicsValues(sapMaterialNumber, classNumber);

            IRfcFunction material = destination.Repository.CreateFunction("BAPI_MATERIAL_GET_DETAIL");
            material.SetValue("MATERIAL", sapMaterialNumber);
            material.Invoke(destination);
            var message = material.GetStructure("RETURN").GetString("TYPE");
            if (message == "A" || message == "E" || message == "X")
                throw new InvalidDataException("BAPI_MATERIAL_GET_DETAIL failed.");

            IRfcStructure generalData = material.GetStructure("MATERIAL_GENERAL_DATA");
            string description = generalData.GetString("MATL_DESC");
            string sapUOM = generalData.GetString("BASE_UOM");

            CreateMaterialInARAS(sapMaterialNumber, description, className, sapUOM);
        }

        public static bool CheckIfMaterialAlreadyExists(string itemNumber)
        {
            Item part = inn.newItem("Part", "get");
            part.setProperty("item_number", itemNumber.TrimStart(new char[] { '0' }));
            part.setProperty("classification", "Raw Material");
            Item result = part.apply();

            return Found(result);
        }

        public static void GetCharacteristicsValues(string sapMaterialNumber, string classNumber)
        {
            IRfcFunction materialClassCharacteristics = destination.Repository.CreateFunction("BAPI_OBJCL_GETDETAIL");
            materialClassCharacteristics.SetValue("OBJECTKEY", sapMaterialNumber);
            materialClassCharacteristics.SetValue("OBJECTTABLE", "MARA");
            materialClassCharacteristics.SetValue("CLASSTYPE", "001");
            materialClassCharacteristics.SetValue("CLASSNUM", classNumber);
            materialClassCharacteristics.SetValue("UNVALUATED_CHARS", "X");
            materialClassCharacteristics.Invoke(destination);
            foreach (IRfcStructure status in materialClassCharacteristics.GetTable("RETURN"))
            {
                if (new[] { "A", "E", "X" }.Contains(status.GetString("TYPE")))
                    throw new InvalidDataException("BAPI_OBJCL_GETDETAIL failed.");
            }

            IRfcTable objectValue = materialClassCharacteristics.GetTable("ALLOCVALUESCHAR");
            arasSAPPropertyValues.Clear();
            foreach (IRfcStructure row in objectValue)
            {
                foreach (KeyValuePair<string, string> arasSAPproperty in arasSAPproperties)
                {
                    if (arasSAPproperty.Value == (string)row.GetValue("CHARACT"))
                    {
                        arasSAPPropertyValues.Add(new Tuple<string, string, string>(arasSAPproperty.Key, arasSAPproperty.Value, (string)row.GetValue("VALUE_CHAR")));
                    }
                }
            }
        }

        private static string GetSAPUnitOfMeasure(string sapUOM)
        {
            return sapUOM switch
            {
                "ST" => "Pc",
                "KG" => "kg",
                "M2" => "m2",
                "LM" => "lm",
                "M" => "m",
                "ML" => "ml",
                "G" => "g",
                "M3" => "m3",
                "L" => "l",
                _ => throw new InvalidDataException("Unmapped SAP unit of measure."),
            };
        }
    }
}
