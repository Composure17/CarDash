import pathlib
import tempfile
import unittest

from Tools.prepare_fusion import integrate_project_package


class ProjectPackageIntegrationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = pathlib.Path(directory.name) / "generate_project.py"

    def run_generator(self, source):
        self.path.write_text(source, encoding="utf-8")
        integrate_project_package(self.path)
        objects = {}
        env = {"add": lambda name, body: objects.setdefault(name, body),
               "dash_link": "DASH_LINK", "dash_product": "DASH_PRODUCT", "local_package": "DASH_PACKAGE",
               "package_build": "UPSTREAM_LINK", "package_product": "UPSTREAM_PRODUCT",
               "package_ref": "UPSTREAM_PACKAGE"}
        exec(compile(self.path.read_text(encoding="utf-8"), str(self.path), "exec"), env)
        return objects

    def test_legacy_empty_objects_receive_the_main_package(self):
        result = self.run_generator('''add('frameworks', 'isa = PBXFrameworksBuildPhase; files = ();')
add('target', 'isa = PBXNativeTarget; dependencies = ();')
add('project', 'isa = PBXProject; projectRoot = ""; targets = ();')
add('widget-target', 'isa = PBXNativeTarget; dependencies = ();')
''')
        self.assertIn("files = (DASH_LINK,)", result["frameworks"])
        self.assertIn("packageProductDependencies = (DASH_PRODUCT,)", result["target"])
        self.assertIn("packageReferences = (DASH_PACKAGE,)", result["project"])
        self.assertNotIn("DASH", result["widget-target"])

    def test_existing_upstream_dependencies_and_widget_are_preserved(self):
        result = self.run_generator('''# 中文注释 exercises byte-based AST offsets.
add("frameworks", f"isa = PBXFrameworksBuildPhase; files = ({package_build},);")
add("target", f"isa = PBXNativeTarget; packageProductDependencies = ({package_product},); dependencies = (WIDGET,);")
add("project", f"isa = PBXProject; projectRoot = ''; packageReferences = ({package_ref},); targets = (APP,WIDGET,);")
add("widget-target", "isa = PBXNativeTarget; dependencies = ();")
''')
        self.assertIn("files = (DASH_LINK,UPSTREAM_LINK,)", result["frameworks"])
        self.assertIn("packageProductDependencies = (DASH_PRODUCT,UPSTREAM_PRODUCT,)", result["target"])
        self.assertEqual(result["target"].count("packageProductDependencies"), 1)
        self.assertIn("dependencies = (WIDGET,)", result["target"])
        self.assertIn("packageReferences = (DASH_PACKAGE,UPSTREAM_PACKAGE,)", result["project"])
        self.assertNotIn("DASH", result["widget-target"])

    def test_spacing_and_quote_style_do_not_change_dependency_selection(self):
        result = self.run_generator('''add("frameworks", "isa=PBXFrameworksBuildPhase; files  =  (EXISTING,);")
add("target", "isa=PBXNativeTarget; packageProductDependencies=(EXISTING,);")
add("project", "isa=PBXProject; packageReferences = (EXISTING,);")
''')
        self.assertIn("DASH_LINK,EXISTING,", result["frameworks"])
        self.assertIn("DASH_PRODUCT,EXISTING,", result["target"])
        self.assertIn("DASH_PACKAGE,EXISTING,", result["project"])

    def test_ambiguous_app_targets_fail_before_writing(self):
        source = "add('frameworks', 'files=();')\nadd('target','x;')\nadd('target','y;')\nadd('project','z;')\n"
        self.path.write_text(source, encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "ambiguous"):
            integrate_project_package(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), source)

    def test_unknown_framework_layout_fails_before_writing(self):
        source = "add('frameworks', 'unknown;')\nadd('target','x;')\nadd('project','y;')\n"
        self.path.write_text(source, encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "property layout"):
            integrate_project_package(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), source)


if __name__ == "__main__":
    unittest.main()
